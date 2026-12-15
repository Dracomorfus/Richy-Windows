"""Read-only, aggregate-only measurement of explicit shell escalation requests."""

from collections import Counter
import json
import os
from pathlib import Path
import re
import time
from uuid import UUID

from native import ROOT

LIMIT = 100
WINDOW_SECONDS = 30 * 60
MARKER = re.compile(r"""['"]?sandbox_permissions['"]?\s*:\s*['"]require_escalated['"]""")
CATEGORIES = (
    ("checkpoint", r"Richy[.]cmd\s+checkpoint\b"),
    ("task_write", r"Richy[.]cmd\s+state\s+(?:set|capture|forget)\b"),
    ("process_stop", r"\bStop-Process\b"),
    ("process_lookup", r"\bGet-CimInstance\b"),
    ("resume", r"Richy[.]cmd\s+resume\b"),
    ("display", r"Richy[.]cmd\s+show\b"),
)


def session_path():
    try:
        thread = str(UUID(os.environ.get("CODEX_THREAD_ID", "")))
    except ValueError:
        raise ValueError("Run this command inside the current Codex chat.") from None

    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    sessions = (base / "sessions").resolve()
    matches = list(sessions.glob(f"*/*/*/rollout-*-{thread}.jsonl"))
    if len(matches) != 1 or matches[0].resolve() != matches[0] or not matches[0].is_file():
        raise ValueError("Expected one ordinary session file for this chat.")
    return matches[0], thread


def check_header(stream, thread):
    record = json.loads(stream.readline())
    meta = record.get("payload", {})
    if (
        record.get("type") != "session_meta"
        or meta.get("id") != thread
        or not meta.get("cwd")
        or Path(meta["cwd"]).resolve() != ROOT
    ):
        raise ValueError("The session does not match this chat and checkout.")


def category(command):
    for label, pattern in CATEGORIES:
        if re.search(pattern, command, re.IGNORECASE):
            return label
    return "other"


def request(item):
    if item.get("type") == "custom_tool_call" and item.get("name") == "exec":
        text = item.get("input", "")
        if isinstance(text, str) and MARKER.search(text):
            return category(text)
    if item.get("type") == "function_call" and item.get("name") == "exec_command":
        try:
            args = json.loads(item.get("arguments", ""))
        except (TypeError, ValueError):
            return None
        if isinstance(args, dict) and args.get("sandbox_permissions") == "require_escalated":
            return category(str(args.get("cmd", "")))
    return None


class CounterState:
    """Correlate only a single matching command between a tool call and its return."""

    def __init__(self):
        self.seen = set()
        self.pending = {}
        self.categories = Counter()
        self.results = Counter()

    def add(self, record):
        item = record.get("payload", {})
        kind = item.get("type")
        if record.get("type") == "event_msg" and kind == "item_completed" and self.pending:
            command = item.get("item", {})
            if command.get("type") != "CommandExecution":
                return
            label = category(str(command.get("command", "")))
            matches = [codes for family, codes in self.pending.values() if label == family]
            for codes in matches:
                codes.append(command.get("exit_code") if len(matches) == 1 and label != "other" else None)
            return
        if record.get("type") != "response_item":
            return
        key = item.get("call_id")
        if not key:
            return
        if kind in ("custom_tool_call_output", "function_call_output"):
            result = self.pending.pop(key, None)
            if result:
                codes = result[1]
                if len(codes) == 1 and type(codes[0]) is int:
                    self.results["zero_exit" if codes[0] == 0 else "nonzero_exit"] += 1
                else:
                    self.results["unmatched"] += 1
            return
        if key not in self.seen and (label := request(item)):
            self.seen.add(key)
            self.categories[label] += 1
            self.pending[key] = (label, [])

    def read(self, stream, ceiling=None):
        while ceiling is None or len(self.seen) < ceiling:
            offset = stream.tell()
            line = stream.readline()
            if not line or not line.endswith(b"\n"):
                stream.seek(offset)
                break
            if not any(
                tag in line[:512] for tag in (b'"custom_tool_call', b'"function_call', b'"CommandExecution"')
            ):
                continue
            self.add(json.loads(line))

    def summary(self):
        return dict(
            requests=len(self.seen),
            categories=dict(self.categories),
            exits=dict(self.results),
            pending=len(self.pending),
            human_prompts=None,
        )


def observe(watch):
    path, thread = session_path()
    state = CounterState()
    with path.open("rb") as stream:
        check_header(stream, thread)
        state.read(stream)
        baseline = len(state.seen)
        print(json.dumps(dict(snapshot=state.summary())), flush=True)
        if not watch:
            return
        deadline = time.monotonic() + WINDOW_SECONDS
        previous = state.summary()
        while len(state.seen) < baseline + LIMIT and time.monotonic() < deadline:
            time.sleep(max(0, min(5, deadline - time.monotonic())))
            if time.monotonic() >= deadline:
                break
            if (
                not os.path.samestat(os.fstat(stream.fileno()), path.stat())
                or path.stat().st_size < stream.tell()
            ):
                raise ValueError("The session file changed. Start a fresh observation.")
            state.read(stream, baseline + LIMIT)
            current = state.summary()
            if current != previous:
                print(json.dumps(dict(new_requests=len(state.seen) - baseline, total=current)), flush=True)
                previous = current
        print(json.dumps(dict(finished=True, new_requests=len(state.seen) - baseline)), flush=True)
