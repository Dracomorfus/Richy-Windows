"""Translate Richy launches to native CLI arguments. Never invoke a shell."""

import os
from pathlib import Path
import shutil
import subprocess
from providers import locate
import sys
from uuid import uuid4

import connections

START = (
    "Start Richy. Read AGENTS.md and 01_resume/CONTEXT.md. Recover only this chat using "
    ".\\Richy.cmd resume and list the project skills using .\\Richy.cmd skills. Briefly report readiness, "
    "then wait for my request. Leave the workspace as you found it during this startup check."
)


def require_opencode():
    result = subprocess.run(
        [shutil.which("opencode") or "opencode", "--version"], capture_output=True, text=True, timeout=15
    )
    version = result.stdout.strip().removeprefix("opencode ").lstrip("v").split(".")
    if (
        result.returncode
        or len(version) < 2
        or version[0] != "2"
        or not version[1].isdigit()
        or int(version[1]) < 5
    ):
        raise ValueError("Richy needs OpenCode 2.5.x or newer in the 2.x series (mini and standalone).")


def codex_approval(machine):
    if machine.get("codex_auto_review") is not True:
        return ["--sandbox", "workspace-write", "--ask-for-approval", "on-request"]

    # --approve-for-me selects workspace-write and conflicts with an explicit --sandbox.
    flags = ["--approve-for-me"]
    if os.environ.get("RICHY_HOME") or not machine.get("home"):
        return flags

    from sync import ordinary

    folder = Path(machine["home"]) / "MCPFS"
    try:
        ordinary(folder.parent)
        ordinary(folder)
        if folder.is_dir() and folder.resolve(strict=True) == folder:
            flags.extend(["--add-dir", str(folder)])
    except (OSError, RuntimeError, ValueError):
        # An unverified path must never expand the workspace.
        pass
    return flags


def command(settings, worker=False, *, machine=None):
    binary = connections.client(settings.get("provider", "codex"))
    model = ["--model", settings["model"]] if settings.get("model") else []
    if binary == "codex":
        if worker:
            return [
                "codex",
                *model,
                "--ask-for-approval",
                "never",
                "exec",
                "--sandbox",
                "workspace-write",
                "--ephemeral",
                "-",
            ]
        return ["codex", *model, *codex_approval(machine or {}), START]
    if binary == "claude":
        if worker:
            return [
                "claude",
                *model,
                "--print",
                "--no-session-persistence",
                "--permission-mode",
                "acceptEdits",
                "--tools",
                "Read,Glob,Grep,Edit,Write",
            ]
        return ["claude", *model, "--permission-mode", "default", START]
    require_opencode()
    if worker:
        return ["opencode", "run", "--standalone", *model]
    return ["opencode", "mini", "--standalone", *model, "--prompt", START]


def environment(binary):
    # Never let the new agent bind checkpoints to its launching agent's chat.
    env = os.environ.copy()
    for key in ("CODEX_THREAD_ID", "RICHY_CHAT_ID", "CLAUDE_CODE_SESSION_ID", "OPENCODE_SESSION_ID"):
        env.pop(key, None)
    if binary != "codex":
        env["RICHY_CHAT_ID"] = str(uuid4())
    return env


def bundled_direct_mode(executable):
    # The Windows desktop bundle can run the UI but lacks the standalone
    # package required to start the shared server. Older builds lack this flag.
    if tuple(s.casefold() for s in Path(executable).parts[-3:]) != ("app", "resources", "codex.exe"):
        return False
    try:
        help_text = subprocess.run(
            [executable, "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return help_text.returncode == 0 and "--no-daemon" in help_text.stdout.split()


def resolve_launch(args):
    """Launch by absolute path and make the same CLI visible to its child tools."""
    client = args[0]
    executable = locate(client)
    if not executable:
        raise ValueError(f"Missing {client}. Open Richy.cmd manage, choose Edit setup and install the client.")
    env = environment(client)
    args[0] = executable
    if client == "codex" and args[-1] == START and bundled_direct_mode(executable):
        args.insert(1, "--no-daemon")
    directory = str(Path(executable).parent)
    if Path(executable).is_absolute() and directory not in env.get("PATH", "").split(os.pathsep):
        env["PATH"] = os.pathsep.join(filter(None, (env.get("PATH"), directory)))
    return env


def run_session(args, env):
    from native import local, ROOT
    import threading

    stop = threading.Event()
    enabled = local() / "vaults/auto.dpapi"

    def sync_once():
        if not enabled.is_file():
            return
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    str(ROOT / "_tools/backup.py"),
                    "sync",
                    "--apply",
                    "--background",
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=240,
            )
            if result.returncode:
                print("Workspace sync paused. Review Richy.cmd backup sync.", file=sys.stderr)
        except (OSError, subprocess.SubprocessError):
            print("Workspace sync unavailable.", file=sys.stderr)

    def interval():
        while not stop.wait(900):
            sync_once()

    sync_once()
    thread = threading.Thread(target=interval, daemon=True)
    thread.start()
    try:
        return subprocess.call(args, env=env)
    finally:
        stop.set()
        thread.join()
        sync_once()
        from peer.cli import flush
        flush()


def launch():
    from native import config, home, ROOT

    machine = config()
    if not machine.get("github") or not (home() / "MCPFS").is_dir():
        raise ValueError("Run Richy.cmd setup first.")
    os.chdir(ROOT)
    args = command(connections.read(ROOT), machine=machine)
    client = args[0]
    env = resolve_launch(args)
    if args[-1].endswith(START):
        from native import DEFAULT_NAME, identity

        if machine.get("home") and "name" not in machine and sys.stdin and sys.stdin.isatty():
            import setup

            machine["name"] = setup.ask_name()
            setup.save_profile(machine)
        name = identity(machine)["name"]
        if name != DEFAULT_NAME:
            args[-1] = (
                f'Start Richy. Your display name for this chat is "{name}". '
                + START.removeprefix("Start Richy. ")
            )
    if client == "claude":
        args[1:1] = ["--session-id", env["RICHY_CHAT_ID"]]
    if client == "codex":
        from peer.cli import prepare_launch, instruction
        selected = prepare_launch()
        if selected:
            args[-1] = instruction(selected)
    raise SystemExit(run_session(args, env))


if __name__ == "__main__":
    try:
        launch()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Cannot start Richy: {error}")
