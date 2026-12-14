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


def command(settings, worker=False):
    binary = connections.client(settings.get("provider", "codex"))
    if not locate(binary):
        raise ValueError(f"Install {binary} with its Windows installer or choose another provider.")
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
        return ["codex", *model, "--sandbox", "workspace-write", "--ask-for-approval", "on-request", START]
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


def launch():
    from native import config, home, ROOT

    if not config().get("github") or not (home() / "MCPFS").is_dir():
        raise ValueError("Run Richy.cmd setup first.")
    os.chdir(ROOT)
    args = command(connections.read(Path(__file__).resolve().parents[1]))
    env = environment(args[0])
    if args[0] == "claude":
        args[1:1] = ["--session-id", env["RICHY_CHAT_ID"]]
    args[0] = locate(args[0]) or args[0]
    raise SystemExit(run_session(args, env))


if __name__ == "__main__":
    try:
        launch()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"Cannot start Richy: {error}")
