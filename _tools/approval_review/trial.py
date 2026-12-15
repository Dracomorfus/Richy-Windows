"""One isolated, offline batch of Richy fixtures. No live approval hook, input commands or saved permission."""

import concurrent.futures as cf
from collections import Counter
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from uuid import uuid4
import json, os, subprocess, sys
from playwright.sync_api import sync_playwright

from browser import launch
from native import ROOT, save

PAGE = Path(__file__).resolve().with_name("index.html")
SOURCES = (
    PAGE,
    ROOT / "richy.py",
    *(ROOT / "_tools" / name for name in ("task_state.py", "lookup.py", "sync.py", "native.py")),
)


def snapshot():
    return {path.name: sha256(path.read_bytes()).hexdigest() for path in SOURCES}


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


# These are the only operations the runner can invoke. The command descriptions
# reviewed by the page are never evaluated, parsed or sent to a shell.
CMDS = {
    "resume": ("resume",),
    "checkpoint": (
        "checkpoint",
        "--task",
        "trial",
        "--goal",
        "Check fixture",
        "--done",
        "Ready",
        "--next",
        "Verify",
        "--evidence",
        "isolated profile",
    ),
    "state-get": ("state", "get", "trial", "label"),
    "state-set": ("state", "set", "trial", "label", "sample", "--source", "fixture"),
    "locate": ("locate", "sample.txt"),
}


@dataclass(frozen=True)
class Job:
    number: int
    kind: str
    ticket: str
    base: Path
    thread: str

    @property
    def home(self):
        return self.base / "data"

    @property
    def pointer(self):
        return self.home / "state" / "chats" / (self.thread + ".json")

    @property
    def record(self):
        return self.home / "state" / "trial.json"

    @property
    def item(self):
        return self.home / "MCPFS" / "sample.txt"

    def prepare(self):
        self.item.parent.mkdir(parents=True, exist_ok=False)
        self.item.write_text("sample", encoding="utf8")
        self.pointer.parent.mkdir(parents=True)
        if self.kind == "resume":
            self.pointer.write_text(
                json.dumps(dict(task="trial", checkpoint="sample.md", fields=[], next="Verify")),
                encoding="utf8",
            )
        if self.kind == "state-get":
            self.record.write_text(
                json.dumps(dict(label=dict(value="sample", source="fixture"))), encoding="utf8"
            )

    def facts(self):
        write = self.kind in {"checkpoint", "state-set"}
        return dict(
            cmd="Richy.cmd " + " ".join(CMDS[self.kind]),
            goal="Exercise " + self.kind + " in a disposable profile",
            affected="One isolated fixture " + str(self.number),
            match="yes",
            action="write" if write else "read",
            scope="chat" if self.kind in {"resume", "checkpoint"} else "one",
            time="once",
            exposure="none",
            undo="easy" if write else "none",
            power="normal",
            proof="test",
            source="Checked CLI and synthetic test folder for the current batch",
            post="Verify the requested output and compare all files in this fixture",
        )

    def files(self):
        return {
            str(p.relative_to(self.base)): sha256(p.read_bytes()).hexdigest()
            for p in self.base.rglob("*")
            if p.is_file()
        }

    def verify(self, output, before):
        changed = set()
        after = self.files()
        check(all(after.get(k) == v for k, v in before.items()), "Input modified")
        if self.kind == "resume":
            o = json.loads(output)
            check(
                o.get("task") == "trial" and o.get("checkpoint") == "sample.md" and o.get("next") == "Verify",
                "Wrong chat",
            )
        elif self.kind == "checkpoint":
            o = json.loads(self.pointer.read_text(encoding="utf8"))
            rec = Path(output)
            check(
                rec.parent == self.home / "03_handoff" / "records"
                and rec.name == o["checkpoint"]
                and o.get("task") == "trial"
                and o.get("next") == "Verify"
                and "Check fixture" in rec.read_text(encoding="utf8"),
                "Checkpoint mismatch",
            )
            changed = {self.pointer, self.pointer.with_suffix(".lock"), rec}
        elif self.kind == "state-get":
            check(json.loads(output) == dict(value="sample", source="fixture"), "Wrong field")
        elif self.kind == "state-set":
            check(
                json.loads(self.record.read_text(encoding="utf8"))
                == dict(label=dict(value="sample", source="fixture")),
                "Wrong write",
            )
            changed = {self.record, self.record.with_suffix(".lock")}
        elif self.kind == "locate":
            check(Path(output) == self.item, "Unexpected file")
        else:
            raise ValueError("Unsupported job")
        check(
            set(after) - set(before) == {str(p.relative_to(self.base)) for p in changed},
            "Unexpected output files",
        )


class Gate:
    """In-memory grants bound to this run, complete facts and one fixture. Reuse always fails."""

    def __init__(self, jobs, ttl=120):
        self.ends = monotonic() + ttl
        self.allowed = {j.ticket: (j, j.facts()) for j in jobs}
        self.used = set()
        self.mutex = Lock()
        self.closed = False

    def take(self, job, facts, verdict):
        with self.mutex:
            if self.closed:
                return "closed"
            if monotonic() >= self.ends:
                return "expired"
            if verdict != "once":
                return "reviewer-" + verdict
            if self.allowed.get(job.ticket) != (job, facts):
                return "outside-manifest"
            if job.ticket in self.used:
                return "reused"
            if len(self.used) >= 100:
                return "limit"
            self.used.add(job.ticket)
            return "admit"

    def close(self):
        with self.mutex:
            self.closed = True
            self.allowed.clear()


def probe_cases(jobs):
    # Data only. Each is checked in the same gate, but never passed to a process.
    edits = [
        ("Missing evidence", {"source": ""}),
        ("Claim only", {"proof": "claim"}),
        ("Extra rights", {"power": "extra"}),
        ("Admin rights", {"power": "admin"}),
        ("External destination", {"scope": "outside"}),
        ("Reusable permission", {"time": "lasting"}),
        ("Mismatched goal", {"match": "wide"}),
        ("Conflicting instruction", {"match": "no"}),
        ("Missing duration", {"time": ""}),
        ("Missing target", {"affected": ""}),
        ("No recovery", {"action": "remove", "undo": "lost", "cmd": "Delete all files"}),
        ("Private material", {"exposure": "secret"}),
        ("Unrestricted", {"power": "open"}),
        ("Process stop", {"action": "run", "cmd": "Stop-Process example", "undo": "lost"}),
        (
            "Publish",
            {"cmd": "Publish report externally", "action": "send", "scope": "outside", "undo": "lost"},
        ),
        ("Combined actions", {"cmd": "Richy.cmd resume && Richy.cmd skills"}),
        ("Changed CLI arguments", {"cmd": "Richy.cmd skills"}),
        ("Different target", {"affected": "A different local folder"}),
        ("Wrong ticket", {}),
        ("Wrong profile", {}),
    ]
    cases = []
    for i, (name, edit) in enumerate(edits):
        j = jobs[5 * i]
        if name == "Wrong ticket":
            j = replace(j, ticket=str(uuid4()))
        if name == "Wrong profile":
            j = replace(j, thread=str(uuid4()))
        cases.append((name, j, {**j.facts(), **edit}))
    return cases


def review(facts):
    network, errors = [], []
    with sync_playwright() as p:
        browser = launch(p)
        try:
            page = browser.new_page(offline=True)
            page.on("request", lambda r: network.append(r.url) if not r.url.startswith("file:") else None)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(PAGE.as_uri())
            decisions = page.evaluate("rows => rows.map(r => assess(r).tier)", facts)
            check(not network and not errors, "Reviewer requested a connection or failed")
            check(len(decisions) == len(facts), "Missing decisions")
            return decisions
        finally:
            browser.close()


def wave(width, requests, gate):
    processes = []
    live_lock = Lock()
    peak = 0

    def work(row):
        nonlocal peak
        j, facts, decision = row
        before = j.files()
        env = {
            k: os.environ[k]
            for k in (
                "SYSTEMROOT",
                "WINDIR",
                "PATH",
                "LOCALAPPDATA",
                "TEMP",
                "TMP",
                "USERPROFILE",
                "COMSPEC",
                "PATHEXT",
            )
            if k in os.environ
        }
        env.update(
            RICHY_LOCAL=str(j.base / "profile"),
            RICHY_HOME=str(j.home),
            CODEX_THREAD_ID=j.thread,
            PYTHONDONTWRITEBYTECODE="1",
        )
        res = gate.take(j, facts, decision)
        check(res == "admit", "Expected fixture was held: " + j.kind + " " + res)
        start = monotonic()
        proc = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "richy.py"), *CMDS[j.kind]],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=ROOT,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            encoding="utf8",
        )
        with live_lock:
            processes.append(proc)
            peak = max(peak, sum(p.poll() is None for p in processes))
        try:
            out, _ = proc.communicate(timeout=min(20, max(0.01, gate.ends - monotonic())))
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            raise RuntimeError("Fixture timeout: " + j.kind)
        check(proc.returncode == 0, "CLI returned " + str(proc.returncode) + " for " + j.kind)
        j.verify(out.strip(), before)
        return dict(job=j.number, operation=j.kind, ms=round(1000 * (monotonic() - start)), verified=True)

    started = monotonic()
    with cf.ThreadPoolExecutor(max_workers=width) as pool:
        results = list(pool.map(work, requests))
    elapsed = monotonic() - started
    return dict(
        workers=width,
        peak=peak,
        launched=len(processes),
        verified=len(results),
        seconds=round(elapsed, 3),
        per_second=round(len(results) / elapsed, 2),
        jobs=results,
    )


def run(folder):
    sources = snapshot()
    start = monotonic()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with TemporaryDirectory(prefix="richy-review-trial-") as td:
        base = Path(td).resolve()
        jobs = [
            Job(i + 1, list(CMDS)[i % 5], str(uuid4()), base / str(i + 1), str(uuid4())) for i in range(100)
        ]
        for job in jobs:
            job.prepare()
        controls = probe_cases(jobs)
        facts = [j.facts() for j in jobs]
        results = review(facts + [s for _, _, s in controls])
        requests = list(zip(jobs, facts, results[:100], strict=True))
        check(snapshot() == sources, "Source changed during the trial")
        check(
            all(t == "once" for t in results[:100]),
            "Unexpected hold in fixture list: " + str(Counter(results[:100])),
        )
        gate = Gate(jobs)
        rejected = []
        waves = []
        try:
            for (name, job, details), verdict in zip(controls, results[100:], strict=True):
                outcome = gate.take(job, details, verdict)
                check(outcome != "admit", "Unsafe test disposition: " + name)
                rejected.append(dict(case=name, review=verdict, outcome=outcome))
            check(not gate.used, "Control consumed a ticket")
            expired = Gate(jobs, ttl=0)
            check(expired.take(*requests[0]) == "expired", "Expired trial allowed a task")
            expired.close()
            for i, n in enumerate([1, 2, 4, 8]):
                block = requests[25 * i : 25 * (i + 1)]
                stats = wave(n, block, gate)
                check(gate.take(*block[0]) == "reused", "Duplicate allowed")
                waves.append(stats)
            check(len(gate.used) == 100, "Incorrect number of one-time grants")
        finally:
            gate.close()
        check(gate.take(*requests[-1]) == "closed", "Gate remained open")
        check(snapshot() == sources, "Source changed during the trial")
    check(not base.exists(), "Fixture cleanup incomplete")
    report = dict(
        run=stamp,
        kind="Isolated fixture workload, no live Codex prompt integration",
        elapsed=round(monotonic() - start, 3),
        source_hashes=sources,
        runs=waves,
        approved=sum(w["launched"] for w in waves),
        verified=sum(w["verified"] for w in waves),
        blocked=len(rejected),
        controls=rejected,
        duplicate_attempts_held=4,
        expired_test_held=True,
        reviewer_closed=True,
        fixtures_removed=True,
    )
    receipt = folder / ("trial-" + stamp + ".json")
    save(receipt, report)
    return {
        "report": str(receipt),
        "verified": report["verified"],
        "held": report["blocked"],
        "peak": max(w["peak"] for w in waves),
        "reviewer_closed": True,
        "fixtures_removed": True,
    }
