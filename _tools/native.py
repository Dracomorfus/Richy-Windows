"""Windows primitives shared by the workflow and process adapters."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_NAME = "Richy"


def display_name(value):
    """One local label shared by setup, Windows UI, terminal titles and new chats."""
    if not isinstance(value, str):
        raise ValueError("Enter a name or leave it blank for Richy.")
    name = unicodedata.normalize("NFC", value.strip(" ")) or DEFAULT_NAME
    if (
        not name[0].isalpha()
        or any(not (c.isalnum() or unicodedata.category(c).startswith("M") or c in " -'’") for c in name)
        or len(name.encode("utf-16-le")) > 48
    ):
        raise ValueError("Start with a letter. Use up to 24 characters, including spaces, hyphens or apostrophes.")
    return name


def identity(machine=None):
    machine = config() if machine is None else machine
    name = display_name(machine.get("name", DEFAULT_NAME))
    return dict(name=name, initial=name[0].upper()[0])


def tool_paths(env, registered):
    """Preserve existing command precedence and add current Windows installation paths."""
    extra = []
    for line in (ROOT / "_tools/WindowsPaths.txt").read_text(encoding="utf8").splitlines():
        base, folder = line.split("/", 1)
        if env.get(base):
            path = Path(env[base]) / folder
            if path.is_absolute() and path.is_dir():
                extra.append(str(path))
    paths = {}
    for item in [*env.get("PATH", "").split(os.pathsep), *registered, *extra]:
        item = item.strip().strip('"')
        if item and Path(item).is_absolute():
            paths.setdefault(os.path.normcase(os.path.normpath(item)), item)
    return list(paths.values())


def refresh_path():
    """WinGet changes the registry while existing terminals retain stale PATH values."""
    if os.name != "nt":
        return
    import winreg

    registered = []
    for hive, key in (
        (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
        (winreg.HKEY_CURRENT_USER, "Environment"),
    ):
        try:
            with winreg.OpenKey(hive, key) as handle:
                value, kind = winreg.QueryValueEx(handle, "Path")
            if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
                registered.extend(os.path.expandvars(value).split(os.pathsep))
        except OSError:
            continue
    os.environ["PATH"] = os.pathsep.join(tool_paths(os.environ, registered))


def local():
    return Path(
        os.environ.get("RICHY_LOCAL") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "RichyWindows"
    )


def config():
    file = local() / "machine.json"
    return json.loads(file.read_text(encoding="utf8")) if file.is_file() else {}


def home():
    location = os.environ.get("RICHY_HOME") or config().get("home")
    if not location or not Path(location).is_absolute():
        raise ValueError("Choose an absolute home outside the checkout with Richy.cmd setup --home PATH.")
    path = Path(location).resolve()
    if ROOT in path.parents or path in ROOT.parents or ROOT == path:
        raise ValueError("Choose a private data home outside the code repository.")
    return path


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()  # Windows does not replace an open temporary file.
            os.replace(tmp.name, path)
        finally:
            tmp.close()
            Path(tmp.name).unlink(missing_ok=True)


def save(path, value):
    atomic(path, (json.dumps(value, indent=2) + "\n").encode())


def ps(script, data=None, timeout=25):
    if sys.platform != "win32":
        raise OSError("Requires an interactive Windows desktop.")
    if script not in {"Protect.ps1", "Hardware.ps1", "Attention.ps1", "Desktop.ps1"}:
        raise ValueError("Unknown desktop operation")
    # Use fixed native commands. Dynamic arguments are JSON on stdin only.
    command = (ROOT / "_tools" / script).read_text(encoding="utf8")
    p = subprocess.run(
        ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive", "-STA", "-Command", command],
        input=json.dumps(data or {}),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=timeout,
        errors="replace",
    )
    if p.returncode:
        raise RuntimeError(p.stderr.strip()[:360] or "PowerShell failed.")
    return json.loads(p.stdout.lstrip("\ufeff"))


if os.name == "nt":
    import msvcrt
    import time

    class fcntl:
        LOCK_EX, LOCK_NB = 1, 2

        @staticmethod
        def flock(stream, flags):
            # The descriptor stays open for the whole critical section.
            stream.seek(0)
            end = time.monotonic() + 30
            while True:
                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    return
                except OSError as exc:
                    if flags & fcntl.LOCK_NB or time.monotonic() >= end:
                        raise BlockingIOError("Richy file is busy.") from exc
                    time.sleep(0.05)
else:
    import fcntl as fcntl
