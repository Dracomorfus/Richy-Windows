"""Optional Windows tray and keyboard access to the existing Richy launcher."""

import argparse
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

import connections
from native import ROOT, config, home, identity, local, save

DEFAULTS = {"new": "Ctrl+Alt+Shift+R", "menu": "Ctrl+Alt+Space", "dropdown": "Ctrl+Alt+Backtick"}
ACTIONS = ("menu", "new", "dropdown", "models", "stop")
MESSAGE = 0x8000 + 371
MODS = {"Ctrl": 2, "Alt": 1, "Shift": 4}


def hotkeys(overrides):
    rows = {}
    for action, default in DEFAULTS.items():
        parts = (overrides.get(action) or default).split("+")
        key = parts[-1].title()
        mods = [p.title() for p in parts[:-1]]
        if len(set(mods)) != len(mods) or not set(mods) <= MODS.keys() or len(mods) < 2:
            raise ValueError("Use two or three different modifiers from Ctrl, Alt, Shift.")
        vk = {"Space": 32, "Backtick": 192}.get(key)
        if re.fullmatch("[A-Z0-9]", key):
            vk = ord(key)
        if not vk:
            raise ValueError("Use a letter, digit, Space or Backtick.")
        canonical = [m for m in MODS if m in mods]
        label = "+".join([*canonical, key])
        if any(v["label"] == label for v in rows.values()):
            raise ValueError("Choose distinct shortcuts.")
        rows[action] = dict(
            label=label, mods=sum(MODS[m] for m in mods), key=vk, id=ACTIONS.index(action) + 1
        )
    return rows


def identifier():
    token = sha256((str(ROOT).casefold() + "|" + str(local()).casefold()).encode()).hexdigest()[:12]
    return "Richy.Windows." + token


def folder():
    return local() / "launcher" / identifier()


def icon_path(initial):
    return folder() / f"monogram-{ord(initial):x}.ico"


def command(drop, terminal, python, root):
    # Windows Terminal parses semicolons as command separators, even inside a quoted path.
    if any(";" in str(path) for path in (root, python)):
        raise ValueError("Use installation paths without semicolons for Windows Terminal.")
    brand = identity()
    title = brand["name"] + (" Drop-down " + identifier()[-6:] if drop else "")
    args = [
        "-w",
        "new",
        *(["-f"] if drop else []),
        "new-tab",
        "--title",
        title,
        "--suppressApplicationTitle",
        "-d",
        str(root),
        str(python),
        str(root / "richy.py"),
        "start",
    ]
    return dict(file=terminal, args=subprocess.list2cmdline(args), title=title)


def cached_models():
    """Optional Codex suggestions. Leave credentials and other profile files alone."""
    path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "models_cache.json"
    try:
        if not path.is_file() or path.stat().st_size > 8 * 1024**2:
            return []
        models = json.loads(path.read_text(encoding="utf-8-sig")).get("models", [])
        return list(
            dict.fromkeys(
                connections.model_id(row["slug"])
                for row in models
                if isinstance(row, dict) and row.get("visibility") == "list" and row.get("slug")
            )
        )[:60]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def profile():
    data = connections.read(ROOT)
    return {"provider": data.get("provider", "codex"), "model": data.get("model", "default")}


def choose(provider, model):
    data = connections.read(ROOT)
    connections.set_provider(data, provider, model.strip() or "default")
    connections.save(ROOT, data)
    return profile()


def options():
    file = folder() / "keys.json"
    return hotkeys(json.loads(file.read_text()) if file.is_file() else {})


def endpoint(action=None):
    user = ctypes.windll.user32
    find = user.FindWindowW
    find.restype = ctypes.c_void_p
    hwnd = find(None, identifier())
    if hwnd and action:
        if not user.PostMessageW(ctypes.c_void_p(hwnd), MESSAGE, ACTIONS.index(action) + 1, 0):
            raise ValueError("Windows could not reach the Richy tray.")
    return bool(hwnd)


def terminal_status():
    """Use a working alias or standalone executable without requiring a Store install."""
    exe = shutil.which("wt.exe")
    if exe:
        return dict(state="ready", executable=exe)
    base = os.environ.get("LOCALAPPDATA")
    if base and (Path(base) / "Microsoft/WindowsApps/wt.exe").is_file():
        return dict(
            state="missing_path",
            repair=r"Add %LOCALAPPDATA%\Microsoft\WindowsApps to your user PATH and retry.",
        )
    probe = (
        "$ErrorActionPreference = 'Stop'; "
        "if (Get-AppxPackage -Name Microsoft.WindowsTerminal) { 'installed' } else { 'missing' }"
    )
    try:
        package = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", probe],
            capture_output=True, text=True, timeout=6, check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        package = None
    if package == "installed":
        return dict(
            state="missing_alias",
            repair="Windows Terminal is installed. Enable wt.exe in Settings > App execution aliases and retry.",
        )
    if package == "missing":
        return dict(
            state="missing_package",
            repair=(
                "Install Windows Terminal, then retry. "
                "Run winget.exe install --id Microsoft.WindowsTerminal --exact --source winget"
            ),
        )
    return dict(
        state="unknown",
        repair=(
            "Could not check Windows Terminal. Verify wt.exe and run "
            "Get-AppxPackage Microsoft.WindowsTerminal in PowerShell."
        ),
    )


def status(*, terminal=None):
    state = folder() / "status.json"
    running = endpoint()
    details = json.loads(state.read_text(encoding="utf-8-sig")) if running and state.is_file() else {}
    return dict(
        running=running,
        shortcuts={k: v["label"] for k, v in options().items()},
        terminal=terminal or terminal_status(),
        **details,
    )


def refresh_shortcuts(old, new):
    # A name change must never opt the user into shortcuts or startup.
    if folder().is_dir():
        try:
            shortcut(False, False, previous=old["name"], brand=new)
        except subprocess.CalledProcessError as exc:
            raise ValueError("Could not update Start shortcuts. Check for a conflicting name.") from exc


def shortcut(install, startup, *, previous=None, brand=None):
    brand = brand or identity()
    python = Path(sys.executable).with_name("pythonw.exe")
    if install and not python.exists():
        raise ValueError("Start menu links need Windows pythonw.exe.")
    arguments = {
        action: subprocess.list2cmdline([str(ROOT / "_tools/launcher.py"), action])
        for action in ("menu", "start")
    }
    body = dict(
        python=str(python), root=str(ROOT), owner=identifier(), install=install, startup=startup,
        previous=previous, icon=str(icon_path(brand["initial"])), **brand, **arguments
    )
    return json.loads(
        subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-STA",
                "-Command",
                (ROOT / "_tools/Links.ps1").read_text(encoding="utf8"),
            ],
            input=json.dumps(body),
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=20,
            check=True,
        ).stdout.lstrip("\ufeff")
    )


def stop():
    if endpoint("stop"):
        for _ in range(100):
            if not endpoint():
                return
            time.sleep(0.05)
        raise ValueError("Close the existing tray using its Quit command.")


def start(action):
    running = endpoint(None if action == "start" else action)
    if not running and (not config().get("github") or not (home() / "MCPFS").is_dir()):
        raise ValueError("Run Setup.cmd first.")
    terminal = terminal_status()
    if "repair" in terminal and (not running or action == "start"):
        raise ValueError(terminal["repair"])
    if running:
        return status(terminal=terminal)
    folder().mkdir(parents=True, exist_ok=True)
    python = Path(sys.executable).with_name("python.exe")
    if not python.is_file():
        python = Path(sys.executable)
    (folder() / "status.json").unlink(missing_ok=True)
    brand = identity()
    request = dict(
        **brand,
        icon=str(icon_path(brand["initial"])),
        root=str(ROOT),
        workspace=str(home() / "MCPFS"),
        identity=identifier(),
        keys=options(),
        initialAction=0 if action == "start" else ACTIONS.index(action) + 1,
        message=MESSAGE,
        status=str(folder() / "status.json"),
        settings=str(connections.settings_file(ROOT)),
        python=str(python),
        prefs=profile(),
        codex=cached_models(),
        new=command(False, terminal["executable"], python, ROOT),
        dropdown=command(True, terminal["executable"], python, ROOT),
    )
    script = (ROOT / "_tools/Launcher.ps1").read_text(encoding="utf8")
    with (folder() / "launcher.log").open("wb") as log:
        child = subprocess.Popen(
            ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
            cwd=ROOT,
            stdin=subprocess.PIPE,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        child.stdin.write(json.dumps(request).encode("ascii"))
        child.stdin.close()
    for _ in range(240):
        if endpoint() and (folder() / "status.json").is_file():
            return status(terminal=terminal)
        if child.poll() is not None:
            break
        time.sleep(0.075)
    raise ValueError(f"Tray startup failed. Check {folder() / 'launcher.log'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        nargs="?",
        default="menu",
        choices=(*ACTIONS, "start", "status", "install", "uninstall", "configure", "reset", "select"),
    )
    parser.add_argument(
        "--startup", action="store_true", help="Also start the tray at Windows sign-in with install"
    )
    for name in DEFAULTS:
        parser.add_argument("--" + name + "-key", dest=name)
    args = parser.parse_args()
    if args.action == "select":
        request = json.load(sys.stdin)
        return choose(request["provider"], request["model"])
    if os.name != "nt":
        raise ValueError("The tray requires Windows 11.")
    if args.startup and args.action != "install":
        parser.error("Use install --startup")
    if args.action == "status":
        return status()
    if args.action in ("stop", "uninstall"):
        stop()
        return shortcut(False, False) if args.action == "uninstall" else status()
    if args.action in ("configure", "reset"):
        updated = {k: v["label"] for k, v in options().items()} if args.action == "configure" else {}
        updated.update({k: getattr(args, k) for k in DEFAULTS if getattr(args, k)})
        keys = hotkeys(updated)
        running = endpoint()
        if running:
            stop()
        save(folder() / "keys.json", {k: v["label"] for k, v in keys.items()})
        return start("start") if running else status()
    if args.action == "install":
        details = start("start")
        return {**details, **shortcut(True, args.startup)}
    return start(args.action)


if __name__ == "__main__":
    try:
        result = main()
        if sys.stdout:
            print(json.dumps(result))
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as exc:
        message = str(exc)
        if not sys.stderr and os.name == "nt":
            ctypes.windll.user32.MessageBoxW(None, message, identity()["name"], 16)
        else:
            print(message, file=sys.stderr)
        sys.exit(1)
