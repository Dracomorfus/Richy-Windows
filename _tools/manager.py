"""Native setup and management. Settings still belong to the CLI."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import connections
import launcher
from codex_stdio import CodexSession
import setup
import vm
from native import ROOT, config, display_name, identity


def configured():
    machine = config()
    path = Path(machine.get("home") or "")
    return bool(
        machine.get("github")
        and path.is_absolute()
        and all((path / folder).is_dir() for folder in ("MCPFS", "state"))
    )


def state():
    machine = config()
    settings = connections.read(ROOT)
    return dict(
        ready=configured(),
        **identity(machine),
        ask_name="name" not in machine,
        github=machine.get("github", ""),
        shortcuts={key: value["label"] for key, value in launcher.options().items()},
        folder=machine.get("home") or str(Path.home() / "RichyData"),
        provider=settings.get("provider", "codex"),
        model=settings.get("model", ""),
    )


def indicator(label, detail, tone="neutral"):
    return dict(label=label, detail=detail, tone=tone)


def github_status(show_account=False):
    saved = config().get("github")
    if not saved and not show_account:
        return indicator("Not linked", "Sign in to GitHub and save your setup.")
    active = setup.github()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", active):
        raise ValueError("Unexpected GitHub login")
    if not saved:
        result = indicator("Not linked", "Save your setup to link this GitHub account.")
    elif active.casefold() != saved.casefold():
        result = indicator("Mismatch", "GitHub CLI is using another account. Run gh auth switch.", "warning")
    else:
        result = indicator("Connected", "GitHub CLI verified the saved account.", "good")
    if show_account:
        result["account"] = "@" + active
    return result


def codex_status(show_account=False):
    with CodexSession() as session:
        response = session.request("account/read", {"refreshToken": False})
    account = response["account"]
    if account is None:
        if response.get("requiresOpenaiAuth") is False:
            return indicator("External provider", "The selected provider does not require an OpenAI login.")
        return indicator("Signed out", "Sign in to Codex to use this client.")
    if account["type"] == "apiKey":
        return indicator("API key", "Codex uses an API key. No account email is available.", "good")
    if account["type"] != "chatgpt":
        return indicator("External provider", "Check the provider account in Codex.")
    result = indicator("Signed in", "Codex CLI is signed in with ChatGPT.", "good")
    email = account.get("email")
    if show_account and isinstance(email, str) and len(email) <= 254 and re.fullmatch(r"[^\s@]+@[^\s@]+", email):
        result["account"] = email
    return result


def langfuse_status():
    if not connections.read(ROOT)["langfuse"]:
        return indicator("Off", "Regression tracing is off for this checkout.")
    required = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
    if not all(os.environ.get(key, "").strip() for key in required):
        return indicator("Needs setup", "Set the Langfuse public key, secret key and HTTPS base URL.", "warning")
    setup.check_langfuse(timeout=20)
    return indicator("Connected", "Authentication verified. This check sends no traces.", "good")


def vm_status():
    if not vm.COMPOSE.is_file():
        return indicator("Not set up", "The optional Windows lab is not configured on this PC.")
    state = vm.manage("status", status_timeout=10)["state"]
    if state == "running":
        return indicator("Running", "The lab container is running. Open the console to check the desktop.", "good")
    if state == "paused":
        return indicator("Paused", "The lab container is paused.")
    if state == "exited":
        return indicator("Stopped", "The lab container has stopped.")
    if state in ("absent", "created"):
        return indicator("Not started", "The lab is configured. No container is running.")
    if state == "restarting":
        return indicator("Restarting", "The lab container is restarting. Refresh again shortly.", "warning")
    return indicator("Unverified", "Check the lab container in Docker Desktop.", "warning")


CHECKS = {
    "codex": (codex_status, "Open Codex to check your account, then refresh."),
    "github": (github_status, "Check your connection and GitHub CLI sign-in."),
    "langfuse": (langfuse_status, "Check the Langfuse SDK, credentials and HTTPS base URL."),
    "vm": (vm_status, "Check Docker Desktop and the local engine on the physical host."),
}


def service_status(service, *, show_account=False):
    check, hint = CHECKS[service]
    try:
        if service in ("github", "codex"):
            return check(show_account=show_account)
        return check()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError):
        # Only explicit account checks return display names. Never forward provider errors.
        return indicator("Unverified", hint, "warning")


def selection(request):
    path = setup.location(request["folder"].strip())
    prefs = connections.read(ROOT)
    provider = request["provider"]
    model = request["model"].strip() or "default"
    connections.set_provider(prefs, provider, model)
    args = ["--home", str(path), "--provider", provider, "--model", model]
    if "name" in request:
        args.extend(["--name", display_name(request["name"])])
    return args


def rename(request):
    if not configured():
        raise ValueError("Finish setup before changing the name.")
    machine = config()
    machine["name"] = display_name(request["name"])
    setup.save_profile(machine)
    return state()


def run_setup(*args):
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(ROOT / "richy.py"), "setup", *args],
        cwd=ROOT,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        timeout=1200 if "--install" in args else 120,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip()[-280:] or "Setup failed. Run Richy.cmd setup --check.")
    if "--install" not in args:
        return json.loads(result.stdout)
    # pip and npm share stdout with setup. Verify against fresh settings instead.
    return None


def apply(request):
    args = selection(request)
    user = setup.github()
    if config().get("github") not in (None, user):
        raise ValueError(
            "Different GitHub account. Switch back with gh auth switch or rebind using Richy.cmd setup."
        )
    if request["install"] is True:
        args.insert(0, "--install")
    run_setup(*args)
    return verify()


def verify():
    result = run_setup("--check")
    info = state()
    info["message"] = (
        f"GitHub and data folder verified. Sign in to your client or start {info['name']}."
        if result["provider_installed"]
        else "GitHub and data folder verified. Choose Edit setup to install the missing model client."
    )
    return info


def enable_tray(action):
    # start() also checks the current Terminal installation when the tray already exists.
    info = launcher.start("start")
    pid = info.get("pid")
    if not info.get("running") or type(pid) is not int or pid <= 0 or not isinstance(info.get("conflicts"), list):
        raise ValueError("Could not verify shortcut registration. Run Richy.cmd launcher status and retry.")
    if info["conflicts"]:
        keys = ", ".join(info["conflicts"])
        raise ValueError(f"Tray running. Shortcuts already in use: {keys}. Use Richy.cmd launcher configure.")
    if action == "startup":
        try:
            links = launcher.shortcut(True, True)
        except subprocess.SubprocessError as exc:
            raise ValueError("Could not add shortcuts. Check for conflicting Start or Startup links.") from exc
        if not (links.get("start_menu") and links.get("startup")):
            raise ValueError("Could not verify Start and sign-in shortcuts.")
    return {"registered": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for action in ("state", "apply", "verify", "rename"):
        group.add_argument("--" + action, action="store_true", help=argparse.SUPPRESS)
    group.add_argument("--tray", choices=("start", "startup"), help=argparse.SUPPRESS)
    group.add_argument("--status", choices=CHECKS, help=argparse.SUPPRESS)
    parser.add_argument("--show-account", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.status:
        return service_status(args.status, show_account=args.show_account)
    if args.state:
        return state()
    if args.verify:
        return verify()
    if args.apply:
        return apply(json.load(sys.stdin))
    if args.rename:
        return rename(json.load(sys.stdin))
    if os.name != "nt":
        raise ValueError("Richy Manager requires Windows 11.")
    if args.tray:
        return enable_tray(args.tray)
    sys.exit(subprocess.call(["cmd.exe", "/d", "/c", "Setup.cmd"], cwd=ROOT))


if __name__ == "__main__":
    try:
        result = main()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        sys.exit(1)
    print(json.dumps(result))
