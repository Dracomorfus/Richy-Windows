"""Manager contract tests require no installer, credentials, desktop or model calls."""

import json
import subprocess
from unittest.mock import call, patch
from xml.etree import ElementTree

from test_workflow import Case, ROOT
import connections
import manager
import native


class Manager(Case):
    target = "tool/manage"

    def setUp(self):
        super().setUp()
        self.repo = self.tmp / "source"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.enterContext(patch.object(manager, "ROOT", self.repo))
        self.request = dict(folder=str(self.data), provider="codex", model="", install=False)

    def test_new_returning_and_missing_data(self):
        self.assertFalse(manager.state()["ready"])
        self.assertFalse((native.local() / "machine.json").exists())
        native.save(native.local() / "machine.json", dict(home=str(self.data), github="fixture"))
        self.assertFalse(manager.configured())
        (self.data / "state").mkdir()
        connections.save(self.repo, dict(connections.DEFAULTS, provider="claude", model="sonnet"))
        view = manager.state()
        self.assertTrue(view["ready"])
        self.assertEqual((view["provider"], view["model"]), ("claude", "sonnet"))
        self.assertEqual(view["folder"], str(self.data))

    def test_save_and_check_reuse_cli(self):
        self.request.update(folder=str(self.tmp / "Zoë & Co"), provider="opencode", model="test/demo")
        with (
            patch.object(manager.setup, "github", return_value="fixture"),
            patch.object(manager, "run_setup", side_effect=[{}, {"provider_installed": False}]) as run,
        ):
            info = manager.apply(self.request)
        self.assertIn("missing model client", info["message"])
        self.assertEqual(
            run.call_args_list,
            [
                call("--home", self.request["folder"], "--provider", "opencode", "--model", "test/demo"),
                call("--check"),
            ],
        )

    def test_install_failure_stays_in_setup(self):
        with (
            patch.object(manager.setup, "github", return_value="fixture"),
            patch.object(manager, "run_setup", side_effect=ValueError("Installation failed")) as run,
        ):
            with self.assertRaisesRegex(ValueError, "Installation failed"):
                manager.apply({**self.request, "install": True})
        self.assertEqual(run.call_args.args[0], "--install")
        self.assertEqual(run.call_count, 1)
        self.assertFalse(manager.configured())

    def test_invalid_inputs_do_not_install(self):
        with patch.object(manager.setup, "github") as github:
            for changes in (
                dict(folder=str(ROOT)),
                dict(folder="relative"),
                dict(model="--flag"),
                dict(provider="grok"),
                dict(provider="unknown"),
            ):
                with self.assertRaises(ValueError):
                    manager.apply({**self.request, **changes, "install": True})
            github.assert_not_called()

    def test_account_mismatch_blocks_save(self):
        native.save(native.local() / "machine.json", dict(github="original", home=str(self.data)))
        with (
            patch.object(manager.setup, "github", return_value="different"),
            patch.object(manager, "run_setup") as run,
        ):
            with self.assertRaisesRegex(ValueError, "Different GitHub"):
                manager.apply(self.request)
            run.assert_not_called()
        self.assertEqual(native.config()["github"], "original")

    def test_launcher_and_form(self):
        markup = ElementTree.parse(ROOT / "_tools/Manager.xaml")
        names = {e.get("Name") for e in markup.iter()}
        self.assertTrue(
            {"Folder", "GitHub", "Install", "Provider", "Save", "Status", "Launch", "Edit", "Verify"} <= names
        )
        self.assertIn("richy.py manage", (ROOT / "_tools/Launcher.ps1").read_text())
        self.assertIn('if "%~1"=="" goto :manager', (ROOT / "Setup.cmd").read_text())
        result = self.cli("manage", "--apply", stdin=json.dumps({**self.request, "folder": "relative"}), ok=1)
        self.assertIn("absolute", json.loads(result)["error"])
