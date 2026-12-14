"""Account checks are local. A separate, explicit probe sends one synthetic prompt."""

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import connections
from native import ROOT, local

CLIENTS = {"codex": "@openai/codex", "claude": "@anthropic-ai/claude-code", "opencode": "opencode-ai"}
PACKAGES = {"git": "Git.Git", "gh": "GitHub.cli", "npm": "OpenJS.NodeJS.LTS", "ffmpeg": "Gyan.FFmpeg"}


def locate(client):
    path = shutil.which(client)
    if path or client != "codex" or os.name != "nt":
        return path
    return packaged_codex()


def packaged_codex():
    # The desktop client injects its own CLI directory into PATH. Explorer,
    # Windows Terminal and the tray may inherit neither that nor PowerShell.
    shell = Path(os.environ.get("SystemRoot", "")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if not shell.is_absolute() or not shell.is_file():
        return None
    try:
        cmd = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; (Get-AppxPackage OpenAI.Codex | Select-Object -First 1).InstallLocation"
        reply = subprocess.run(
            [str(shell), "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True,
            encoding="utf-8-sig",
            timeout=12,
        )
        folder = Path(reply.stdout.strip().lstrip("\ufeff"))
        candidate = folder / "app/resources/codex.exe"
        if not reply.returncode and folder.is_absolute() and candidate.is_file():
            return str(candidate)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


def plan(provider):
    client = connections.client(provider)
    return {
        "winget": [v for k, v in PACKAGES.items() if not shutil.which(k)],
        "model_package": None if locate(client) else CLIENTS[client],
        "python": (ROOT / "requirements-windows.txt").read_text().splitlines(),
        "browser": "Microsoft Edge or Chrome",
        "optional": ["workspace", "langfuse"],
    }


def install(provider, workspace=False, langfuse=False):
    if sys.platform != "win32":
        raise ValueError("Run setup --install on Windows.")
    env = local() / "runtime"
    interpreter = env / "Scripts/python.exe"
    if not interpreter.exists():
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
    files = ["windows"] + (["workspace"] if workspace else []) + (["langfuse"] if langfuse else [])
    for item in files:
        subprocess.run(
            [
                str(interpreter),
                "-m",
                "pip",
                "install",
                "--only-binary=:all:",
                "-r",
                str(ROOT / f"requirements-{item}.txt"),
            ],
            check=True,
        )
    client = connections.client(provider)
    if not locate(client):
        npm = shutil.which("npm")
        if not npm:
            raise ValueError("Run Setup.cmd --install to install Node.js.")
        subprocess.run(
            [
                npm,
                "install",
                "--prefix",
                str(local() / "clients"),
                "--no-audit",
                "--no-fund",
                CLIENTS[client],
            ],
            check=True,
        )
        os.environ["PATH"] = (
            str(local() / "clients/node_modules/.bin") + os.pathsep + os.environ.get("PATH", "")
        )
    if not locate(client):
        raise ValueError("Client installation was not confirmed. Check your PATH.")


def binary(name):
    found = locate(connections.client(name))
    if not found:
        raise ValueError(f"Missing {name}. Run Setup.cmd --install --provider {name}.")
    return found


def login(name):
    command = {
        "codex": ["login"],
        "claude": ["auth", "login"],
        "opencode": ["auth", "login"],
        "grok": ["auth", "login", "xai"],
    }[name]
    if subprocess.run([binary(name), *command]).returncode:
        raise ValueError(f"Sign-in was not completed for {name}.")


def status(name, model=None):
    exe = binary(name)

    def check(*args):
        result = subprocess.run([exe, *args], capture_output=True, text=True, errors="replace", timeout=45)
        if result.returncode:
            raise ValueError(
                f"Cannot confirm {name} sign-in. Run Richy.cmd integrations --login --provider {name}."
            )
        return result.stdout

    if name == "codex":
        check("login", "status")
    elif name == "claude":
        data = json.loads(check("auth", "status"))
        if data.get("loggedIn") is not True:
            raise ValueError("Claude Code is signed out.")
    else:
        version = check("--version").strip().split()[-1].lstrip("v")
        if not re.match(r"2\.(?:[5-9]|[1-9][0-9]+)\.", version):
            raise ValueError("This launcher requires OpenCode 2.5 or newer in the 2.x series.")
        entries = json.loads(check("auth", "list", "--format", "json", "--standalone"))
        names = {r.get("id") for r in entries if isinstance(r, dict) and r.get("connections")}
        expected = "xai" if name == "grok" else model.split("/")[0] if model else None
        if not names or (expected and expected not in names):
            raise ValueError("No matching OpenCode account.")
        if model and model not in check("models", "--standalone").splitlines():
            raise ValueError("Configured model not listed.")
    return {
        "provider": name,
        "account": "reported signed in",
        "model": model or "default",
        "live_response": False,
    }


def probe(name, model=None):
    checked = status(name, model)
    marker = "RICHY_" + secrets.token_hex(6)
    prompt = f"Reply with only {marker}. Do not use any tools."
    flag = ["--model", connections.model_id(model)] if model else []
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "response.txt"
        if name == "codex":
            args = [
                "exec",
                "--ephemeral",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "-o",
                str(out),
                *flag,
                prompt,
            ]
        elif name == "claude":
            args = ["--print", "--no-session-persistence", "--tools", "", *flag, prompt]
        else:
            args = ["run", "--standalone", *flag, prompt]
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("CODEX_THREAD_ID", "RICHY_CHAT_ID", "OPENCODE_SESSION_ID", "CLAUDE_CODE_SESSION_ID")
        }
        result = subprocess.run(
            [binary(name), *args],
            cwd=d,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=120,
        )
        answer = out.read_text(encoding="utf8") if name == "codex" and out.exists() else result.stdout
        if result.returncode or answer.strip() != marker:
            raise ValueError(f"Could not verify a fresh {name} reply.")
    return {**checked, "live_response": True}
