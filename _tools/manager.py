"""Native setup and management. Settings still belong to the CLI."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

import connections
import setup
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
        folder=machine.get("home") or str(Path.home() / "RichyData"),
        provider=settings.get("provider", "codex"),
        model=settings.get("model", ""),
    )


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    for action in ("state", "apply", "verify", "rename"):
        group.add_argument("--" + action, action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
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
    sys.exit(subprocess.call(["cmd.exe", "/d", "/c", "Setup.cmd"], cwd=ROOT))


if __name__ == "__main__":
    try:
        result = main()
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}))
        sys.exit(1)
    print(json.dumps(result))
