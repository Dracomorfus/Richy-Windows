"""Local regression receipts with opt-in Langfuse readback and issue sync."""

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import subprocess
import sys
import time
import unittest
from uuid import UUID, uuid4

import connections
from native import ROOT, home, save

sys.path.insert(0, str(ROOT / "tests"))
from fixture_environment import FocusInterrupted


class Results(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cases = {}
        self.interruptions = {}

    def addError(self, test, err):
        if isinstance(err[1], FocusInterrupted):
            self.interruptions[test.id()] = err[1].step
        else:
            self.interruptions.pop(test.id(), None)
        super().addError(test, err)

    def startTest(self, test):
        self.start = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        def included(entries):
            return any(t is test or getattr(t, "test_case", None) is test for t, _ in entries)

        status = (
            "fail"
            if included(self.failures)
            else "interrupted"
            if test.id() in self.interruptions
            else "error"
            if included(self.errors)
            else "blocked"
            if included(self.skipped)
            else "pass"
        )
        name = test.id()
        target = getattr(test, "target", None)
        if not target:
            target = {
                "test_project_board": "tool/github",
                "test_worker_claims": "tool/workers",
                "test_worker_github": "tool/github",
                "test_worker_linear": "tool/linear",
                "test_desktop": "tool/computer",
            }.get(name.split(".")[0], "tool/regress")
        self.cases[name] = (
            target,
            {
                "name": name,
                "status": status,
                **({"step": self.interruptions[name]} if status == "interrupted" else {}),
                "ms": round(1000 * (time.perf_counter() - self.start)),
                "mode": "live" if name.startswith("test_desktop.") else "replay",
            },
        )
        super().stopTest(test)


def compare(previous, current):
    old = {case["name"]: case["status"] for group in previous["targets"].values() for case in group["cases"]}
    return {
        "missing": sorted(old.keys() - current.keys()),
        "new": sorted(current.keys() - old.keys()),
        "regressed": sorted(
            k for k in old.keys() & current.keys()
            if old[k] == "pass" and current[k] not in ("pass", "interrupted")
        ),
        "recovered": sorted(
            k for k in old.keys() & current.keys()
            if old[k] not in ("pass", "interrupted") and current[k] == "pass"
        ),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--offline", action="store_true")
    p.add_argument("--desktop", action="store_true")
    p.add_argument("--compare", type=UUID)
    p.add_argument("--issue", type=connections.issue_id)
    args = p.parse_args()
    if args.offline and args.issue:
        p.error("--offline disables issue updates")
    if args.desktop and sys.platform != "win32":
        p.error("Use --desktop in a signed-in Windows session.")
    config = connections.read(ROOT) if not args.offline else connections.DEFAULTS
    if args.issue and config["tracker"] == "none":
        p.error("Connect a tracker before publishing")
    folder = home() / "regression"
    run = str(uuid4())
    started = datetime.now(UTC).isoformat()
    digest = sha256()
    for pattern in (
        "richy.py",
        "Richy.cmd",
        "Setup.cmd",
        "requirements-*.txt",
        "_tools/WindowsPaths.txt",
        "_tools/**/*.py",
        "_tools/**/*.ps1",
        "_tools/**/*.cs",
        "_tools/**/*.xaml",
        "tests/**/*.py",
        ".agents/skills/*/SKILL.md",
        ".agents/skills/web-designer/scripts/*.*",
        ".agents/skills/web-designer/references/*.md",
        ".agents/skills/web-designer/agents/*.yaml",
        ".agents/skills/web-designer/package*.json",
        ".codex/hooks.json",
        "_tools/approval_review/index.html",
        "_tools/show/view.html",
    ):
        for path in sorted(ROOT.glob(pattern)):
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    revision = digest.hexdigest()[:16]
    suites = unittest.TestSuite()
    for script in sorted((ROOT / "tests").glob("test_*.py")):
        if script.stem == "test_desktop" and not args.desktop:
            continue
        if args.desktop:
            os.environ["RICHY_DESKTOP_TEST"] = "1"
        suites.addTests(unittest.defaultTestLoader.loadTestsFromName(script.stem))
    result = unittest.TextTestRunner(resultclass=Results, verbosity=1).run(suites)
    if not result.cases:
        raise ValueError("No reliable test results")
    targets = {}
    for target, case in result.cases.values():
        targets.setdefault(target, {"revision": revision, "cases": []})["cases"].append(case)
    statuses = {k: v[1]["status"] for k, v in result.cases.items()}
    comparison = {}
    if args.compare:
        previous = json.loads((folder / str(args.compare) / "report.json").read_text())
        comparison = compare(previous, statuses)
    failures = {k: v for k, v in statuses.items() if v != "pass"}
    failures.update({k: "missing" for k in comparison.get("missing", [])})
    passed = not failures and result.wasSuccessful()
    report = dict(
        run=run,
        started=started,
        revision=revision,
        baseline=str(args.compare) if args.compare else None,
        targets=targets,
        comparison=comparison,
        failures=failures,
        passed=passed,
        trace={"mode": "offline"},
    )
    if result.interruptions:
        report["interruptions"] = result.interruptions
    receipt = folder / run / "report.json"
    save(receipt, report)
    ok = passed
    if config["langfuse"]:
        export = subprocess.run(
            [sys.executable, str(ROOT / "tests/evals/publish.py")],
            input=json.dumps(report),
            text=True,
            capture_output=True,
        )
        try:
            report["trace"] = json.loads(export.stdout)
        except ValueError:
            report["trace"] = {"verified": False, "error": "Exporter failed"}
        ok &= report["trace"].get("verified") is True
    if args.issue:
        body = (
            "<!-- richy-regression -->\n## Richy regression\n\n"
            f"Run `{run}` on `{revision}` · {len(statuses)} checks · {len(failures)} failures.\n"
        )
        if report["trace"].get("verified"):
            body += "\n" + report["trace"]["url"]
        try:
            report["issue"] = connections.publish(ROOT, config, args.issue, body, regression=True)
        except (ValueError, RuntimeError, OSError) as e:
            report["issue"] = {"error": str(e)[:200]}
            ok = False
    save(receipt, report)
    receipt.with_name("check.md").write_text("pass\n" if ok else "fail: see report.json\n")
    print(
        json.dumps(
            {**{k: v for k, v in report.items() if k != "targets"}, "cases": len(statuses), "verified": ok},
            indent=2,
        )
    )
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, RuntimeError) as e:
        sys.exit(str(e))
