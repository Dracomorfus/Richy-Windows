"""Open a page, find a file in Explorer, or render an offline presentation."""

import argparse
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from uuid import uuid4
from native import home, identity
from show import visuals
from sync import ordinary

KINDS = (
    "auto",
    "file",
    "image",
    "folder",
    "find",
    "reveal",
    "url",
    "chart",
    "flow",
    "report",
    "timeline",
    "markdown",
    "frame",
)
VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".avi"}
DOCUMENTS = VIDEO | {
    ".png",
    ".jpeg",
    ".jpg",
    ".gif",
    ".webp",
    ".bmp",
    ".svg",
    ".txt",
    ".csv",
    ".md",
    ".pdf",
    ".htm",
    ".html",
    ".json",
    ".docx",
    ".xlsx",
    ".pptx",
}


def web_url(target):
    url = urlsplit(target or "")
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username is not None
        or "\\" in target
        or any(c.isspace() or ord(c) < 32 for c in target)
    ):
        raise ValueError("Use an HTTP or HTTPS page without embedded credentials")
    _ = url.port
    return target


def lookup(name=None):
    """A bare show opens the latest generated HTML. A filename must be unambiguous."""
    roots = [home() / "MCPFS"]
    if not name:
        roots.append(home() / "show")
    if name and (Path(name).name != name or name.startswith(".")):
        raise ValueError("Supply one filename")
    matches = []
    for root in roots:
        ordinary(root)
        for folder, dirs, files in root.walk():
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".") and not (folder / d).is_symlink() and not (folder / d).is_junction()
            ]
            for f in files:
                if f.startswith("."):
                    continue
                if (name and name.casefold() == f.casefold()) or (
                    not name and f.lower().endswith((".html", ".htm"))
                ):
                    ordinary(folder / f)
                    matches.append(folder / f)
    if not matches:
        raise ValueError("No matching file. Supply a URL or file path.")
    if name and len(matches) > 1:
        raise ValueError("Multiple matches. Supply a specific path with show reveal.")
    return max(matches, key=lambda p: p.stat().st_mtime_ns)


def frame(path, at):
    if (
        not path.is_file()
        or path.suffix.lower() not in VIDEO
        or not re.fullmatch(r"(?:\d+:){0,2}\d+(?:\.\d+)?", at)
    ):
        raise ValueError("Use a local video and seconds or HH:MM:SS")
    output = home() / "show" / uuid4().hex / "frame.png"
    output.parent.mkdir(parents=True)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,avi,matroska,webm",
        "-ss",
        at,
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-n",
        str(output),
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=60)
    if result.returncode or not output.exists() or not output.stat().st_size:
        raise ValueError("Cannot extract frame. Check media and timestamp.")
    return output


def launch(kind, location):
    if os.name != "nt":
        raise ValueError("Opening views needs Windows")
    if kind == "reveal":
        subprocess.Popen(["explorer.exe", "/select,", location])
    else:
        if kind != "url" and Path(location).suffix.lower() in {".html", ".htm"}:
            location = Path(location).as_uri()
        os.startfile(location)


def show(
    kind="auto",
    target=None,
    title=None,
    steps=None,
    preview=False,
    label=None,
    value=None,
    interactive=False,
    style="bars",
    note="",
    at="0",
):
    if title is None:
        title = identity()["name"]
    if kind not in KINDS or style not in ("bars", "line", "share"):
        raise ValueError("Unsupported view")
    if kind == "auto":
        if not target:
            target = str(lookup())
        if target.lower().startswith(("https://", "http://")):
            kind = "url"
        else:
            path = Path(target).expanduser()
            kind = "folder" if path.is_dir() else "markdown" if path.suffix.lower() == ".md" else "file"
    if kind == "url":
        location = web_url(target)
    elif kind == "find":
        if not target:
            raise ValueError("Supply a filename")
        location = str(lookup(target))
        kind = "reveal"
    elif kind in ("flow", "chart", "report", "timeline", "markdown"):
        visuals.RUNTIME = home()
        html = kind in ("report", "timeline", "markdown") or (kind == "chart" and interactive)
        if kind == "flow":
            view = visuals.flow(title, steps or [], note)
        elif kind == "timeline":
            if not steps or not 2 <= len(steps) <= 60:
                raise ValueError("Supply 2 to 60 steps.")
            items = "".join(f"<li><strong>{escape(step)}</strong></li>" for step in steps)
            view = visuals.page(
                title, f'<h1>{escape(title)}</h1><ol class="timeline">{items}</ol><p>{escape(note)}</p>'
            )
        elif kind == "markdown":
            from markdown_it import MarkdownIt

            path = Path(target)
            if path.suffix.lower() != ".md" or path.stat().st_size > 2**20:
                raise ValueError("Choose Markdown up to 1 MiB.")
            view = visuals.page(
                path.stem,
                MarkdownIt("commonmark", {"html": False}).render(path.read_text(encoding="utf-8-sig")),
            )
        elif kind == "report":
            title = "Regression results"
            view = visuals.report(home() / "regression", target)
        else:
            name, unit, rows = visuals.read_csv(Path(target), label, value)
            view = (
                visuals.interactive(title, name, unit, rows, note)
                if interactive
                else visuals.chart(title, unit, rows, style, note)
            )
        location = str(visuals.save(title, view, html))
    else:
        path = Path(target).expanduser().resolve(strict=True)
        if kind == "folder" and not path.is_dir():
            raise ValueError("Supply a folder")
        if kind in ("file", "image") and (not path.is_file() or path.suffix.lower() not in DOCUMENTS):
            raise ValueError("Unsupported document. Use reveal to select it instead.")
        location = str(frame(path, at) if kind == "frame" else path)
    if not preview:
        launch(kind, location)
    return {"location": location, "requested_open": not preview}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", nargs="?", default="auto", help="URL, path, or " + ", ".join(KINDS))
    p.add_argument("target", nargs="?")
    p.add_argument("--title")
    p.add_argument("--steps", nargs="+")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--label")
    p.add_argument("--value")
    p.add_argument("--style", choices=("bars", "line", "share"), default="bars")
    p.add_argument("--at", default="0")
    p.add_argument("--note", default="")
    args = p.parse_args()
    if args.kind not in KINDS and args.target is None:
        args.kind, args.target = "auto", args.kind
    try:
        print(json.dumps(show(**vars(args))))
    except ImportError:
        sys.exit("Run Setup.cmd --install for Markdown support.")
    except (ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
