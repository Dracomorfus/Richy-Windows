"""Open a file or URL, select in Explorer, or generate an offline view."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
from native import home
from show import visuals

KINDS = ("file", "image", "folder", "reveal", "url", "chart", "flow", "report")
DOCUMENTS = {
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


def show(
    kind, target=None, title="Richy", steps=None, preview=False, label=None, value=None, interactive=False
):
    if kind not in KINDS:
        raise ValueError("Unsupported view")
    visuals.RUNTIME = home()
    if kind == "url":
        url = urlsplit(target or "")
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or url.username
            or any(c.isspace() for c in target)
        ):
            raise ValueError("Use an HTTP or HTTPS page")
        location = target
    elif kind in ("flow", "chart", "report"):
        html = kind == "report" or (kind == "chart" and interactive)
        if kind == "flow":
            if not steps:
                raise ValueError("Supply --steps")
            view = visuals.flow(title, steps)
        elif kind == "report":
            title = "Regression results"
            view = visuals.report(home() / "regression", target)
        else:
            name, unit, rows = visuals.read_csv(Path(target), label, value)
            view = (
                visuals.interactive(title, name, unit, rows)
                if interactive
                else visuals.chart(title, unit, rows)
            )
        location = str(visuals.save(title, view, html))
    else:
        path = Path(target).expanduser().resolve(strict=True)
        if kind == "folder" and not path.is_dir():
            raise ValueError("Supply a folder")
        if kind in ("file", "image") and (not path.is_file() or path.suffix.lower() not in DOCUMENTS):
            raise ValueError("Unsupported document. Use reveal to select it instead.")
        location = str(path)
    if not preview:
        if os.name != "nt":
            raise ValueError("Opening views needs Windows")
        if kind == "reveal":
            subprocess.Popen(["explorer.exe", "/select,", location])
        else:
            os.startfile(location)
    return {"location": location, "requested_open": not preview}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=KINDS)
    p.add_argument("target", nargs="?")
    p.add_argument("--title", default="Richy")
    p.add_argument("--steps", nargs="+")
    p.add_argument("--preview", action="store_true")
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--label")
    p.add_argument("--value")
    try:
        print(json.dumps(show(**vars(p.parse_args()))))
    except (ValueError, TypeError, OSError) as exc:
        sys.exit(str(exc))
