import json
from fixture_environment import environment
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch, Mock
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "_tools"), str(ROOT / "tests/evals")]
import improve
import publish
import regress
import worker_run


class Worktree(TestCase):
    target = "tool/workers"

    def test_scoped_worker_and_recovery(self):
        with tempfile.TemporaryDirectory() as d, environment(RICHY_LOCAL=str(Path(d) / "W")):
            repo = Path(d) / "src"
            repo.mkdir()

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, text=True).strip()

            git("init", "-q", "-b", "main")
            git("config", "user.email", "test@example.test")
            git("config", "user.name", "Test")
            git("commit", "--allow-empty", "-qm", "Initial")
            task = {
                "worker": "test",
                "id": uuid4().hex,
                "branch": "richy/work/test",
                "paths": ["one.txt"],
                "issue": "TASK-1",
                "base": git("rev-parse", "HEAD"),
            }
            tree = worker_run.prepare(repo, task)
            self.assertEqual(worker_run.prepare(tree, task), tree)
            (tree / "other.txt").write_text("unexpected")
            with self.assertRaisesRegex(RuntimeError, "outside claim"):
                worker_run.verify(repo, task)
            (tree / "other.txt").unlink()

            def write(folder, prompt):
                self.assertIn("one.txt", prompt)
                (folder / "one.txt").write_text("ok")

            with patch.object(worker_run, "_execute", side_effect=write):
                sha = worker_run.run(repo, task, "write one")
            self.assertEqual(sha, worker_run.verify(repo, task))
            self.assertFalse((repo / "one.txt").exists())
            git("worktree", "remove", str(tree))


class Regression(TestCase):
    target = "tool/regress"

    def test_missing_and_recovered(self):
        cases = [{"name": "one", "status": "fail"}, {"name": "two", "status": "pass"}]
        report = {"targets": {"tool/mcp": {"cases": cases}}}
        change = regress.compare(report, {"one": "pass"})
        self.assertEqual(change["missing"], ["two"])
        self.assertEqual(change["recovered"], ["one"])

    def test_trace_confirmation(self):
        # An accepted upload alone is not verification.
        client = Mock()
        client.get_trace_url.return_value = "https://example.test/t/123"
        with (
            patch.object(publish, "observe", return_value=("123", {"x": 1}, {"y": 2})),
            patch.object(publish.time, "sleep"),
            patch.object(publish, "readback") as read,
        ):
            read.return_value = ({"x": 1}, {})
            self.assertFalse(publish.deliver(client, {})["verified"])
            read.return_value = ({"x": 1}, {"y": 2})
            self.assertTrue(publish.deliver(client, {})["verified"])

    def test_history(self):
        with tempfile.TemporaryDirectory() as folder:
            for i in range(3):
                uid = str(uuid4())
                path = Path(folder) / uid
                path.mkdir()
                group = dict(
                    revision="1" * 16,
                    cases=[dict(name="check", status="fail" if i else "pass", mode="replay")],
                )
                report = dict(
                    run=uid,
                    revision="1" * 16,
                    started=f"2026-01-0{i + 1}T00:00:00+00:00",
                    passed=not i,
                    failures={"check": "fail"} if i else {},
                    trace={},
                    targets={"tool/setup": group},
                )
                (path / "report.json").write_text(json.dumps(report))
                (path / "check.md").write_text("fail: see report.json" if i else "pass")
            rows = improve.history(Path(folder))
            self.assertEqual(len(rows), 3)
            self.assertEqual(improve.rank(rows, {})[0]["case"], "check")


class Skills(TestCase):
    def check(self, skill, phrase):
        self.target = "skill/" + skill
        path = ROOT / ".agents/skills" / skill / "SKILL.md"
        guide = path.read_text(encoding="utf8")
        self.assertIn("name: " + skill, guide)
        self.assertIn(phrase, guide)
        self.assertIn("description:", guide)

    def test_web_designer(self):
        self.check("web-designer", 'check-flow.mjs demo "Save trail" "Trail saved"')
        skill = ROOT / ".agents/skills/web-designer"
        with tempfile.TemporaryDirectory() as folder, environment(RICHY_HOME=folder, RICHY_LOCAL=folder):
            (Path(folder) / "MCPFS").mkdir()
            found = subprocess.check_output(
                [sys.executable, str(ROOT / "richy.py"), "locate", "web-designer"], encoding="utf8"
            )
            self.assertEqual(Path(found.strip()), skill / "SKILL.md")
        for name in ("scripts/check-flow.mjs", "scripts/demo.html", "references/interaction-examples.md",
                     "agents/openai.yaml", "package.json", "package-lock.json"):
            self.assertTrue((skill / name).is_file(), name)

    def test_navigation(self):
        self.check("richy-navigation", "vm plan")

    def test_computer_use(self):
        self.check("computer-use", "controls --pid")

    def test_vm(self):
        self.check("windows-vm", "vm down")

    def test_browser(self):
        self.check("background-browser", "browser learn")

    def test_show(self):
        self.check("show-me", "show reveal")

    def test_impact(self):
        self.check("blast-radius", "consumers")

    def test_diagnose(self):
        self.check("diagnosing-bugs", "failing example")

    def test_workspace(self):
        self.check("icm-architect", "walk test")

    def test_enrollment_example_limits_status_output(self):
        self.target = "skill/diagnosing-bugs"
        guide = (ROOT / ".agents/skills/diagnosing-bugs/SKILL.md").read_text(encoding="utf8")
        self.assertIn("0x8018000A", guide)
        self.assertIn("IsDeviceRegisteredWithManagement", guide)
        # Exercise the documented filter on fixtures only. Never query this host or run Markdown.
        match = re.search(r"(?m)^\s*dsregcmd\.exe /status \| Select-String '([^'\r\n]+)' *$", guide)
        self.assertIsNotNone(match)
        fixture = """
$pattern = [Console]::In.ReadToEnd()
'    AzureAdJoined : NO', '    UserPrincipalName : fixture@example.invalid', '    DeviceId : private',
'    AzureAdJoined : YES', '    DeviceAuthStatus : SUCCESS', '    TenantId : private' |
    Select-String -Pattern $pattern | ForEach-Object { $_.Line.Trim() }
"""
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", fixture],
            input=match.group(1), capture_output=True, text=True, timeout=10, check=True,
        )
        self.assertEqual(result.stdout.splitlines(), [
            "AzureAdJoined : NO", "AzureAdJoined : YES", "DeviceAuthStatus : SUCCESS"
        ])
