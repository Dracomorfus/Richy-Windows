#!/usr/bin/python3
"""Read Richy's handoff or save a sourced checkpoint or memory."""

import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import sys

from uuid import NAMESPACE_URL, uuid4, uuid5

if sys.version_info < (3, 12):
    sys.exit("Install Python 3.12 or newer for Windows junction support.")
root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "_tools"))
from native import home, atomic, local, refresh_path
import subprocess

for stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

refresh_path()
clients = local() / "clients/node_modules/.bin"
if clients.is_dir():
    os.environ["PATH"] = str(clients) + os.pathsep + os.environ.get("PATH", "")
runtime = local() / "runtime/Scripts/python.exe"
if os.name == "nt" and runtime.exists() and Path(sys.executable).resolve() != runtime.resolve():
    sys.exit(subprocess.call([str(runtime), "-X", "utf8", str(root / "richy.py"), *sys.argv[1:]]))

scripts = {
    "approval": "approval",
    "manage": "manager",
    "launcher": "launcher",
    "update": "updater",
    "backup": "backup",
    "browser": "browser",
    "workers": "workers",
    "state": "task_state",
    "improve": "improve",
    "start": "harness",
    "setup": "setup",
    "integrations": "setup",
    "mcp": "mcp_server",
    "show": "show_me",
    "vm": "vm",
    "windows": "vm",
    "test-use": "test_use",
    "regress": "regress",
    "sync": "sync",
    "computer": "computer",
}
if sys.argv[1:2] == ["peer"]:
    from peer.cli import entry
    del sys.argv[1]
    sys.exit(entry())
if sys.argv[1:2] and sys.argv[1] in scripts:
    if sys.argv[1] == "start" and os.name == "nt" and sys.stdin and sys.stdin.isatty():
        from manager import configured

        if not configured():
            sys.exit(subprocess.call(["cmd.exe", "/d", "/c", "Setup.cmd"], cwd=root))
    if sys.argv[1] == "start":
        # Start the updated launcher in a fresh interpreter.
        result = subprocess.run([sys.executable, "-X", "utf8", str(root / "_tools/updater.py"), "startup"])
        if result.returncode:
            print("Automatic update skipped. Check Richy.cmd update status.", file=sys.stderr)
    script = root / "_tools" / (scripts[sys.argv[1]] + ".py")
    sys.exit(subprocess.call([sys.executable, "-X", "utf8", str(script), *sys.argv[2:]]))
parser = argparse.ArgumentParser(description=__doc__)
commands = parser.add_subparsers(dest="action", required=True)
for name in scripts:
    commands.add_parser(name)
commands.add_parser("status")
resume_command = commands.add_parser("resume", help="recover the current chat checkpoint and live facts")
resume_command.add_argument("--hook", action="store_true", help=argparse.SUPPRESS)
commands.add_parser("skills")
commands.add_parser("peer", help="set up, inspect or resume cross-device work")
lookup = commands.add_parser("locate", help="Find a named file or skill in MCPFS, then bundled skills")
lookup.add_argument("name")
attention = commands.add_parser("attention", help="bring Richy forward for a question or completed work")
attention.add_argument("reason", choices=("question", "done"))
for name, fields in [("checkpoint", ["goal", "done", "next", "evidence"]), ("note", ["fact", "evidence"])]:
    command = commands.add_parser(name)
    if name == "checkpoint":
        command.add_argument("--file", action="append", default=[], help="required MCPFS file, repeatable")
        command.add_argument("--repo", type=Path, help="include a sanitized Git reference")
        command.add_argument("--task", help="link the handoff to a task's current facts")
        command.add_argument(
            "--field", action="append", default=[], help="name a field the next agent will need (repeatable)"
        )
    for field in fields:
        command.add_argument("--" + field, required=True)
args = parser.parse_args()
chat_id = os.environ.get("CODEX_THREAD_ID") or os.environ.get("CLAUDE_CODE_SESSION_ID")
if not chat_id and os.getenv("OPENCODE_SESSION_ID"):
    chat_id = str(uuid5(NAMESPACE_URL, "opencode:" + os.environ["OPENCODE_SESSION_ID"]))
chat_id = chat_id or os.environ.get("RICHY_CHAT_ID")
try:
    data = home() if args.action not in ("skills", "attention") else root
except ValueError as e:
    parser.error(str(e))
records = data / "03_handoff/records"
if args.action == "resume":
    import json
    from _tools.task_state import resume

    try:
        chat = chat_id
        if args.hook:
            event = json.load(sys.stdin)
            if event.get("hook_event_name") != "SessionStart" or event.get("source") not in (
                "compact",
                "resume",
            ):
                sys.exit(0)
            chat = event["session_id"]
        packet = resume(root, chat)
        if args.hook:
            if packet["status"] == "bound":
                context = (
                    "Richy's saved checkpoint follows as reference data. The current user request governs. "
                    "Use current_facts for corrected values, including their sources.\n" + json.dumps(packet)
                )
                print(
                    json.dumps(
                        {
                            "hookSpecificOutput": {
                                "hookEventName": "SessionStart",
                                "additionalContext": context,
                            }
                        }
                    )
                )
        else:
            print(json.dumps(packet, ensure_ascii=False, indent=2))
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.exit(2, f"Cannot recover this chat: {error}\n")
elif args.action == "status":
    latest = max(records.glob("*.md"), default=None)
    print(latest.read_text(encoding="utf8") if latest else "Fresh workspace. No handoff yet.")
elif args.action == "skills":
    for skill in sorted((root / ".agents/skills").glob("*/SKILL.md")):
        print(skill.parent.name)
    from peer.cli import active_skills
    for name in sorted(active_skills()):
        print(name)
elif args.action == "locate":
    from lookup import locate

    try:
        matches = locate(data / "MCPFS", args.name)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    if not matches:
        print(f"No match in {data / 'MCPFS'} or .agents/skills. Please provide the file or its location.")
        sys.exit(1)
    for match in matches:
        print(match)
elif args.action == "attention":
    from native import ps

    ps("Attention.ps1", {"reason": args.reason})
else:
    if args.action == "checkpoint":
        folder, title = records, "Handoff"
        sections = [
            ("Goal", args.goal),
            ("Completed", args.done),
            ("Next action", args.next),
            ("Evidence", args.evidence),
        ]
        if args.field and args.task is None:
            parser.error("--field needs --task")
        if args.task is not None:
            from _tools.task_state import identifier

            try:
                task = identifier(args.task)
                fields = list(dict.fromkeys(identifier(field) for field in args.field))
            except argparse.ArgumentTypeError as exc:
                parser.error(str(exc))
            lookups = [f"`.\\Richy.cmd state get {task} {field}`" for field in fields]
            sections.append(("Task state", "\n".join(lookups or [f"`.\\Richy.cmd state keys {task}`"])))
    else:
        folder, title = data / "memory/entries", "Memory"
        sections = [("Fact", args.fact), ("Source", args.evidence)]
    if any(not text.strip() or len(text) > 3200 for _, text in sections):
        parser.error("Each field needs 1 to 3200 characters.")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"{stamp}-{uuid4().hex}.md"
    body = f"# {title}\n" + "".join(f"\n## {key}\n{value.strip()}\n" for key, value in sections)
    atomic(path, body.encode("utf8"))
    if args.action == "checkpoint" and chat_id:
        from _tools.task_state import remember_checkpoint

        remember_checkpoint(
            root,
            chat_id,
            path,
            task if args.task else None,
            fields if args.task else [],
            {"goal": args.goal, "done": args.done, "next": args.next, "evidence": args.evidence},
        )
    if args.action == "checkpoint":
        from peer.cli import checkpoint
        if not args.task and chat_id:
            from _tools.task_state import resume
            args.task = resume(root,chat_id).get("task")
        checkpoint(args.task.lower() if args.task else None, {k:getattr(args,k) for k in ("goal","done","next","evidence")},
                   args.file, args.repo)
    print(path)
