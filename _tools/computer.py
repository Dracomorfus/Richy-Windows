"""Windows Computer Use. Target an observed process and window together."""

import argparse
import json
import subprocess
import sys
from native import ps

ACTIONS = (
    "windows",
    "controls",
    "focus",
    "screenshot",
    "invoke",
    "set_value",
    "value",
    "select",
    "focus_control",
    "key",
)


def perform(action, **args):
    if action not in ACTIONS:
        raise ValueError("Unknown action")
    if action != "windows" and any(type(args.get(k)) is not int or args[k] <= 0 for k in ("pid", "hwnd")):
        raise ValueError("Supply pid and hwnd from windows")
    if action == "set_value" and not isinstance(args.get("text"), str):
        raise ValueError("Supply text")
    return ps("Desktop.ps1", dict(action=action, **args))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    for k in ("pid", "hwnd", "name", "id", "text", "key"):
        parser.add_argument("--" + k, type=int if k in ("pid", "hwnd") else str)
    try:
        print(json.dumps(perform(**vars(parser.parse_args())), ensure_ascii=False))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
