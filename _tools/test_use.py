"""Test the signed-in desktop, or exchange one bounded Windows lab case."""

import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys
from uuid import UUID, uuid4

from native import ROOT, home, save
from vm import LAB


def stage(steps, expected):
    exchange = LAB / "exchange"
    if not exchange.is_dir():
        raise ValueError("Configure the physical-host lab first.")
    case = str(uuid4())
    folder = exchange / case
    folder.mkdir()
    request = {"case": case, "steps": steps, "nonce": secrets.token_hex(16)}
    save(home() / "tests" / case / "request.json", {**request, "expected": expected})
    save(folder / "request.json", request)
    return {"case": case, "status": "pending", "request": str(folder / "request.json")}


def reply(request, observed, actions):
    path = Path(request).resolve(strict=True)
    data = json.loads(path.read_text(encoding="utf8"))
    if path.name != "request.json" or str(UUID(data["case"])) != path.parent.name:
        raise ValueError("Unexpected test case")
    if not observed.strip() or not actions.strip():
        raise ValueError("Supply an observation and actions taken.")
    with (path.parent / "result.json").open("x", encoding="utf8") as out:
        json.dump({k: data[k] for k in ("case", "nonce")} | {"observed": observed, "actions": actions}, out)
    return {"status": "submitted", "case": data["case"]}


def collect(case):
    case = str(UUID(case))
    directory = home() / "tests" / case
    req = json.loads((directory / "request.json").read_text())
    path = LAB / "exchange" / case / "result.json"
    if not path.exists():
        return {"case": case, "status": "pending"}
    result = json.loads(path.read_text(encoding="utf8"))
    if (
        req["case"] != case
        or result.get("case") != case
        or result.get("nonce") != req["nonce"]
        or not isinstance(result.get("actions"), str)
        or not result["actions"].strip()
    ):
        raise ValueError("Missing evidence or unrelated receipt")
    status = "pass" if result.get("observed") == req["expected"] else "fail"
    save(directory / "result.json", {**result, "status": status})
    return {"case": case, "status": status}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("run").add_argument("target", choices=["windows", "all"])
    send = sub.add_parser("send")
    send.add_argument("--steps", required=True)
    send.add_argument("--expect", required=True)
    submit = sub.add_parser("reply")
    submit.add_argument("request")
    submit.add_argument("--observed", required=True)
    submit.add_argument("--actions", required=True)
    sub.add_parser("collect").add_argument("case")
    args = p.parse_args()
    try:
        if args.command == "run":
            if sys.platform != "win32":
                p.error("Run this in an unlocked Windows session.")
            sys.exit(subprocess.call([sys.executable, "-X", "utf8", str(ROOT / "tests/test_desktop.py")]))
        if args.command == "send":
            if not args.steps.strip() or not args.expect.strip():
                p.error("Specify the action and an exact expected observation")
            result = stage(args.steps, args.expect)
        elif args.command == "reply":
            result = reply(args.request, args.observed, args.actions)
        else:
            result = collect(args.case)
        print(json.dumps(result))
        sys.exit({"pending": 3, "fail": 1}.get(result["status"], 0))
    except (OSError, ValueError, KeyError) as e:
        p.error(str(e))
