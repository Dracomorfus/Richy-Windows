"""Bind a Windows profile to a private data home, GitHub and optional integrations."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
from providers import locate
import sys
import connections
import providers
from native import ROOT, config, display_name, identity, local, save


def save_profile(machine):
    old, new = identity(), identity(machine)
    refresh = sys.platform == "win32" and old != new
    if refresh:
        import launcher

        launcher.refresh_shortcuts(old, new)
    save(local() / "machine.json", machine)
    if refresh and launcher.endpoint():
        launcher.stop()
        launcher.start("start")


def ask_name():
    current = identity()["name"]
    while True:
        try:
            answer = input(
                f"Would you like to change Richy's name for Windows and new chats? "
                f"Type a name or press Enter to keep {current} > "
            )
            return display_name(answer or current)
        except ValueError as error:
            print(error)


def github():
    for exe in ("gh", "git"):
        if not shutil.which(exe):
            raise ValueError("Install Git and GitHub CLI. See README.md.")
    github_user = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "user", "--jq", ".login"],
        capture_output=True,
        text=True,
        timeout=25,
    )
    if github_user.returncode or not github_user.stdout.strip():
        raise ValueError("Sign in with gh auth login --hostname github.com and retry.")
    return github_user.stdout.strip()


def check_langfuse(timeout=60):
    """Check authentication in isolation without sending a trace."""
    probe = subprocess.run(
        [sys.executable, str(ROOT / "tests/evals/publish.py"), "--check"],
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    receipt = json.loads(probe.stdout) if not probe.returncode else None
    if not isinstance(receipt, dict) or receipt.get("verified") is not True:
        raise ValueError("Verify the optional Langfuse SDK and environment variables.")


def location(raw):
    if not raw or not Path(raw).expanduser().is_absolute():
        raise ValueError("Use an absolute path.")
    path = Path(raw).expanduser().resolve()
    if path == Path(path.anchor) or path == ROOT or ROOT in path.parents or path in ROOT.parents:
        raise ValueError("Use a dedicated folder outside the source tree.")
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--home")
    p.add_argument("--name", type=display_name, help="Display name for this PC. Use Richy to reset.")
    p.add_argument("--drive", help="Dedicated folder inside Google Drive for desktop, or off")
    p.add_argument("--tracker", choices=connections.TRACKERS)
    p.add_argument("--project", type=int)
    p.add_argument("--slots", type=int)
    p.add_argument("--langfuse", action=argparse.BooleanOptionalAction, default=None)
    p.add_argument(
        "--codex-auto-review",
        action=argparse.BooleanOptionalAction,
        help="Use automatic approval review and allow writes to the configured MCPFS in new Codex chats.",
    )
    p.add_argument("--provider", choices=connections.PROVIDERS)
    p.add_argument("--model")
    p.add_argument("--check", action="store_true")
    p.add_argument("--verify", action="store_true", help="Check the selected account connections")
    p.add_argument("--mcp-config", action="store_true")
    p.add_argument("--desktop", action="store_true")
    p.add_argument("--guide", action="store_true")
    p.add_argument("--plan", action="store_true")
    p.add_argument("--install", action="store_true")
    p.add_argument(
        "--workspace",
        action="store_true",
        help="Include optional Google Workspace libraries during installation",
    )
    p.add_argument("--login", action="store_true")
    p.add_argument("--account", action="store_true")
    p.add_argument(
        "--probe", action="store_true", help="Send a small test prompt. May consume provider credit."
    )
    args = p.parse_args()
    if args.plan:
        print(json.dumps(providers.plan(args.provider or "codex"), indent=2))
        return
    if args.guide:
        if not sys.stdin.isatty():
            p.error("Guided setup requires a terminal.")
        if args.name is None:
            args.name = ask_name()
        args.provider = input("Choose codex, claude, opencode or grok [codex] > ").strip() or "codex"
        connections.client(args.provider)
        args.model = input("Model ID (required for Grok, blank for default) > ").strip() or None
        backup_choice = (
            input("Optional backup destination [none/github/workspace] > ").strip().lower() or "none"
        )
        if backup_choice not in ("none", "github", "workspace"):
            p.error("Choose none, github or workspace")
        args.workspace = args.workspace or backup_choice == "workspace"
        args.login = input("Open the model client's sign-in flow? [y/N] > ").lower() == "y"
        args.account = args.login
    if args.install and args.check or args.install and args.verify:
        p.error("Install and verify in separate steps.")
    if args.verify:
        args.check = True
    if args.mcp_config:
        print(
            json.dumps(
                {
                    "mcpServers": {
                        "richy-windows": {
                            "command": sys.executable,
                            "args": ["-X", "utf8", str(ROOT / "richy.py"), "mcp"]
                            + (["--desktop"] if args.desktop else []),
                        }
                    }
                },
                indent=2,
            )
        )
        return
    if args.install:
        providers.install(
            args.provider or connections.read(ROOT).get("provider", "codex"), args.workspace, args.langfuse
        )
    if args.login or args.account or args.probe:
        current = connections.read(ROOT)
        selected = args.provider or current.get("provider", "codex")
        chosen = args.model or (
            current.get("model") if selected == current.get("provider", "codex") else None
        )
        if chosen == "default":
            chosen = None
        if args.probe and selected == "grok" and not (chosen or "").startswith("xai/grok-"):
            raise ValueError("Choose an explicit xai/grok-... model before testing Grok.")
        if args.login:
            providers.login(selected)
        if args.account or args.probe:
            profile = (providers.probe if args.probe else providers.status)(selected, chosen)
            if not (args.install or args.guide or args.home):
                print(json.dumps(profile, indent=2))
                return
            print(json.dumps(profile, indent=2))
    user = github()
    machine = config()
    raw = args.home or machine.get("home")
    if not raw and not args.check and sys.stdin.isatty():
        raw = input("Absolute folder for private Richy files and state > ").strip()
    path = location(raw)
    machine.update(home=str(path), github=user)
    if args.name is not None:
        machine["name"] = args.name
    if args.codex_auto_review is not None:
        machine["codex_auto_review"] = args.codex_auto_review
    if args.drive == "off":
        machine.pop("drive", None)
    elif args.drive:
        machine["drive"] = str(location(args.drive))
    if machine.get("drive"):
        drive = location(machine["drive"])
        if path == drive or path in drive.parents or drive in path.parents:
            raise ValueError("Keep local home and dedicated Drive sync folder separate.")
        if not drive.parent.is_dir():
            raise ValueError("Mount Google Drive and choose a folder under an existing directory.")
    if args.check and any(
        v is not None
        for v in (
            args.home,
            args.name,
            args.codex_auto_review,
            args.drive,
            args.project,
            args.slots,
            args.tracker,
            args.model,
            args.provider,
            args.langfuse,
        )
    ):
        p.error("Run setup with changes separately from --check or --verify.")
    settings = connections.read(ROOT)
    if args.tracker:
        settings["tracker"] = args.tracker
        for k in ("project", "repository", "auto_file"):
            settings.pop(k, None)
    if settings["tracker"] == "github":
        repository = connections.github_origin(ROOT)
        if args.check and settings.get("repository") != repository:
            raise ValueError("Origin changed. Review the tracker first.")
        settings["repository"] = repository
    for name in ("langfuse", "project", "slots"):
        if getattr(args, name) is not None:
            settings[name] = getattr(args, name)
    if args.slots == 0:
        settings.pop("slots", None)
    if args.provider or args.model:
        connections.set_provider(settings, args.provider or settings.get("provider", "codex"), args.model)
    connections.validate(settings)
    if args.check:
        if config().get("github") != user or not all((path / f).is_dir() for f in ("MCPFS", "state")):
            raise ValueError("Run setup to bind this GitHub identity and home.")
    else:
        for f in ("MCPFS", "state", "03_handoff/records", "memory/entries"):
            (path / f).mkdir(parents=True, exist_ok=True)
        connections.save(ROOT, settings)
        save_profile(machine)
    verified = {}
    if args.verify:
        if settings["tracker"] == "github":
            import worker_github

            worker_github.check(settings["repository"])
            if settings.get("project"):
                import project_board

                project_board.inspect(ROOT, settings)
            verified["github_issues"] = True
        if settings["tracker"] == "linear":
            from worker_linear import LinearSession

            with LinearSession() as client:
                if not client.call("get_user", query="me").get("id"):
                    raise ValueError("Linear user not confirmed.")
            verified["linear"] = True
        if settings["langfuse"]:
            check_langfuse()
            verified["langfuse"] = True
    print(
        json.dumps(
            {
                **machine,
                "verified_connections": verified,
                **settings,
                "provider_installed": bool(locate(connections.client(settings.get("provider", "codex")))),
                "windows_vm": "opt-in",
            },
            indent=2,
        )
    )

    if args.guide and backup_choice != "none":
        options = ["connect", backup_choice]
        if backup_choice == "github":
            repo = input("Dedicated private repository name (richy-backup-NAME, blank to skip) > ").strip()
            if not repo:
                return
            options.extend(["--repo", repo])
            if input("Create this new private repository? [y/N] > ").lower() == "y":
                options.append("--create")
            elif input("Connect an existing Richy backup repository with this name? [y/N] > ").lower() != "y":
                return
        else:
            client = input("Google Desktop OAuth JSON file (blank to skip) > ").strip().strip('"')
            if not client:
                return
            options.extend(["--client", client, "--domain", input("Managed Workspace domain > ").strip()])
        subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "richy.py"), "backup", *options], check=True)
        print(
            "Connected. No upload scheduled. To save a snapshot, run Richy.cmd backup save " + backup_choice
        )


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as e:
        sys.exit(str(e))
