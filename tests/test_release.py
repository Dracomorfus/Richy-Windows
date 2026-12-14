import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_tools"))
import updater
import providers


class Release(unittest.TestCase):
    target = "tool/update"

    def git(self, where, *args):
        return subprocess.check_output(
            ["git", "-C", str(where), *args], text=True, stderr=subprocess.PIPE
        ).strip()

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.top = Path(scratch.name)
        self.repo = self.top / "remote"
        self.repo.mkdir()
        self.live = self.top / "installed copy"
        self.git(self.repo, "init", "-q", "-b", "main")
        self.git(self.repo, "config", "user.name", "test")
        self.git(self.repo, "config", "user.email", "test@example.test")
        (self.repo / "richy.py").write_text("""import sys
from pathlib import Path
if sys.argv[1]=='regress' and Path('bad').exists(): sys.exit(1)
if sys.argv[1]=='setup' and Path('fail-installed').exists():sys.exit(1)
""")
        self.first = self.commit("one")
        self.git(self.top, "clone", "-q", str(self.repo), str(self.live))

    def commit(self, name):
        (self.repo / name).write_text("example")
        self.git(self.repo, "add", ".")
        self.git(self.repo, "commit", "-qm", name)
        return self.git(self.repo, "rev-parse", "HEAD")

    def run_update(self, op):
        with updater.lock(self.live):
            return updater.run(self.live, op)

    def test_stage_auto_and_rollback(self):
        self.assertIsNone(self.run_update("startup"))
        self.run_update("enable")
        second = self.commit("new")
        self.assertEqual(self.run_update("stage")["commit"], second)
        self.assertEqual(self.git(self.live, "rev-parse", "HEAD"), self.first)
        self.assertEqual(self.run_update("startup")["commit"], second)
        self.assertEqual(self.run_update("rollback")["commit"], self.first)
        self.assertIn("held", self.run_update("stage")["status"])
        self.run_update("disable")
        self.assertFalse(self.run_update("status")["automatic"])

    def test_bad_candidate_never_installed(self):
        self.commit("bad")
        with self.assertRaisesRegex(ValueError, "Validation failed"):
            self.run_update("apply")
        self.assertEqual(self.git(self.live, "rev-parse", "HEAD"), self.first)

    def test_automatic_rollback(self):
        self.commit("fail-installed")
        with self.assertRaisesRegex(ValueError, "Rolled back"):
            self.run_update("apply")
        self.assertEqual(self.git(self.live, "rev-parse", "HEAD"), self.first)

    def test_dirty_and_changed_origins(self):
        self.run_update("enable")
        self.commit("two")
        (self.live / "mine").write_text("mine")
        with self.assertRaisesRegex(ValueError, "changes"):
            self.run_update("apply")
        self.git(self.live, "remote", "set-url", "origin", "https://github.com/example/project.git")
        with self.assertRaisesRegex(ValueError, "Origin changed"):
            self.run_update("stage")


class Accounts(unittest.TestCase):
    target = "tool/integrations"

    def test_catalog_not_auth(self):
        with (
            patch("providers.binary", return_value="opencode"),
            patch(
                "providers.subprocess.run",
                side_effect=[
                    Mock(returncode=0, stdout="2.5.0"),
                    Mock(returncode=0, stdout='[{"id":"other","connections":[1]}]'),
                ],
            ),
        ):
            with self.assertRaisesRegex(ValueError, "matching"):
                providers.status("grok", "xai/grok-test")

    def test_status_and_fresh_answer(self):
        def reply(cmd, **kwargs):
            if "auth" in cmd:
                return Mock(returncode=0, stdout=json.dumps({"loggedIn": True}))
            return Mock(returncode=0, stdout=cmd[-1].split()[3].rstrip("."))

        with (
            patch("providers.binary", return_value="claude"),
            patch("providers.subprocess.run", side_effect=reply),
        ):
            self.assertFalse(providers.status("claude")["live_response"])
            self.assertTrue(providers.probe("claude")["live_response"])

    def test_signed_out(self):
        with (
            patch("providers.binary", return_value="codex"),
            patch("providers.subprocess.run", return_value=Mock(returncode=1)),
        ):
            with self.assertRaises(ValueError):
                providers.status("codex")

    def test_plan_does_not_install(self):
        with (
            patch("providers.locate", return_value=None),
            patch("providers.shutil.which", return_value=None),
            patch("providers.subprocess.run") as run,
        ):
            self.assertIn("Git.Git", providers.plan("claude")["winget"])
            run.assert_not_called()
