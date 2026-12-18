"""Manager contract tests require no installer, credentials, desktop or model calls."""

import json
import os
import subprocess
import sys
from unittest.mock import call, patch
from fixture_environment import environment
from xml.etree import ElementTree

from test_workflow import Case, ROOT
import connections
import harness
import launcher
import manager
import native
import setup
import vm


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

    def test_personal_name_is_optional_and_local(self):
        machine = dict(home=str(self.data), github="fixture", drive="unchanged")
        (self.data / "state").mkdir()
        native.save(native.local() / "machine.json", machine)
        before = manager.state()
        self.assertEqual(before["name"], "Richy")
        self.assertTrue(before["ask_name"])
        for raw, name, letter in [("  Élan  ", "Élan", "É"), ("nova", "nova", "N"), ("", "Richy", "R")]:
            view = manager.rename({"name": raw})
            self.assertEqual((view["name"], view["initial"]), (name, letter))
            self.assertFalse(view["ask_name"])
            self.assertEqual(native.config(), {**machine, "name": name})
            self.assertEqual(manager.state()["name"], name)
        self.assertFalse(connections.settings_file(self.repo).exists())

    def test_reject_invalid_name_before_installation(self):
        with patch.object(manager.setup, "github") as login:
            for name in ("123", "--flag", "A; new-tab", "A\nB", "A/B", "A" * 25, "N\u202e", None):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    manager.apply({**self.request, "install": True, "name": name})
            login.assert_not_called()

    def test_name_prompt_once_and_new_chat(self):
        native.save(native.local() / "machine.json", dict(github="fixture", home=str(self.data)))
        with (
            patch.object(harness.connections, "read", return_value={"provider": "codex"}),
            patch.object(harness, "resolve_launch", return_value={}),
            patch.object(harness, "run_session", return_value=0) as run,
            patch.object(sys.stdin, "isatty", return_value=True),
            patch("builtins.input", side_effect=["--flag", "Nova"]) as prompt,
            patch("builtins.print"),
            patch.object(launcher, "endpoint", return_value=False),
            patch("os.chdir"),
        ):
            for _ in range(2):
                with self.assertRaises(SystemExit):
                    harness.launch()
                startup = run.call_args.args[0][-1]
                self.assertIn('"Nova"', startup)
                self.assertIn(r".\Richy.cmd resume", startup)
            self.assertEqual(prompt.call_count, 2)
        self.assertEqual(native.config()["name"], "Nova")
        tab = launcher.command(False, "wt.exe", "python.exe", self.repo)
        self.assertEqual(tab["title"], "Nova")
        self.assertIn("Nova Drop-down", launcher.command(True, "wt.exe", "python.exe", self.repo)["title"])

    def test_rename_round_trip_without_login(self):
        native.save(native.local() / "machine.json", dict(github="fixture", home=str(self.data)))
        (self.data / "state").mkdir()
        for name in ("Luna Rose", "Zoë", "Richy"):
            result = json.loads(self.cli("manage", "--rename", stdin=json.dumps({"name": name})))
            self.assertEqual(result["name"], name)
            self.assertEqual(result["initial"], name[0])
            self.assertEqual(json.loads(self.cli("manage", "--state"))["name"], name)
        self.assertFalse(launcher.folder().exists())

    def test_setup_name_and_preservation(self):
        with (
            patch.object(setup, "ROOT", self.repo),
            patch.object(setup, "github", return_value="fixture"),
            patch.object(launcher, "endpoint", return_value=False),
            patch.object(setup, "locate", return_value=None),
            patch("builtins.print"),
        ):
            for args in (["--home", str(self.data), "--name", "Nova"], [], ["--check"]):
                with patch.object(sys, "argv", ["setup", *args]):
                    setup.main()
                self.assertEqual(native.config()["name"], "Nova")
            self.assertNotIn("name", connections.read(self.repo))
        self.assertIn("--name", manager.selection({**self.request, "name": "Nova"}))

    def test_codex_review_is_explicit_and_machine_local(self):
        def configure(*args):
            with patch.object(sys, "argv", ["setup", *args]):
                setup.main()

        with (
            patch.object(setup, "ROOT", self.repo),
            patch.object(setup, "github", return_value="fixture"),
            patch.object(setup, "locate", return_value=None),
            patch("builtins.print"),
        ):
            configure("--home", str(self.data))
            self.assertFalse(native.config().get("codex_auto_review", False))
            configure("--codex-auto-review")
            configure("--model", "demo")
            configure("--check")
            self.assertIs(native.config()["codex_auto_review"], True)
            self.assertNotIn("codex_auto_review", connections.read(self.repo))
            for check in ("--check", "--verify"):
                with patch("sys.stderr"), self.assertRaises(SystemExit) as rejected:
                    configure(check, "--no-codex-auto-review")
                self.assertEqual(rejected.exception.code, 2)
                self.assertIs(native.config()["codex_auto_review"], True)
            configure("--no-codex-auto-review")
            self.assertIs(native.config()["codex_auto_review"], False)
            self.assertEqual(connections.read(self.repo)["model"], "demo")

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

    def test_github_status_requires_the_saved_account(self):
        with patch.object(setup, "github", return_value="fixture") as login:
            self.assertEqual(manager.service_status("github")["label"], "Not linked")
            native.save(native.local() / "machine.json", dict(github="fixture"))
            manager.state()
            login.assert_not_called()
            self.assertEqual(manager.service_status("github")["label"], "Connected")
            login.return_value = "another-user"
            mismatch = manager.service_status("github")
            self.assertEqual(mismatch["label"], "Mismatch")
            self.assertNotIn("another-user", json.dumps(mismatch))
            login.side_effect = subprocess.TimeoutExpired("sensitive-command", 1)
            failure = manager.service_status("github")
            self.assertEqual(failure["tone"], "warning")
            self.assertNotIn("sensitive-command", json.dumps(failure))

    def test_langfuse_status_respects_opt_in_and_requires_evidence(self):
        keys = dict(
            LANGFUSE_PUBLIC_KEY="example",
            LANGFUSE_SECRET_KEY="private-value",
            LANGFUSE_BASE_URL="https://example.invalid",
        )
        with (
            patch.object(connections, "read", return_value={"langfuse": False}) as settings,
            patch.dict(os.environ, keys),
            patch.object(subprocess, "run") as run,
        ):
            self.assertEqual(manager.service_status("langfuse")["label"], "Off")
            settings.return_value = {"langfuse": True}
            with patch.dict(os.environ, LANGFUSE_SECRET_KEY=""):
                self.assertEqual(manager.service_status("langfuse")["label"], "Needs setup")
            run.assert_not_called()
            run.return_value = subprocess.CompletedProcess([], 0, '{"verified": true}')
            self.assertEqual(manager.service_status("langfuse")["label"], "Connected")
            self.assertEqual(run.call_args.args[0][-1], "--check")
            for output in ('{}', '{"verified": "false"}', 'private-value', '{"verified": false}'):
                run.return_value.stdout = output
                result = manager.service_status("langfuse")
                self.assertEqual(result["tone"], "warning")
                self.assertNotIn("private-value", json.dumps(result))

    def test_vm_status_only_inspects_configured_lab(self):
        compose = self.tmp / "compose.json"
        with patch.object(vm, "COMPOSE", compose), patch.object(vm, "manage") as check:
            self.assertEqual(manager.service_status("vm")["label"], "Not set up")
            check.assert_not_called()
            compose.touch()
            states = {
                "running": "Running", "paused": "Paused", "exited": "Stopped",
                "absent": "Not started", "restarting": "Restarting", "unknown": "Unverified",
            }
            for state, label in states.items():
                check.return_value = {"state": state}
                self.assertEqual(manager.service_status("vm")["label"], label)
            check.side_effect = RuntimeError("private Docker details")
            failure = manager.service_status("vm")
            self.assertEqual(failure["tone"], "warning")
            self.assertNotIn("private Docker details", json.dumps(failure))
            self.assertEqual(check.call_args_list, [call("status", status_timeout=10)] * (len(states) + 1))

    def test_unconfigured_status_cli(self):
        for service in ("github", "vm"):
            self.assertEqual(json.loads(self.cli("manage", "--status", service))["tone"], "neutral")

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


class Tray(Case):
    target = "tool/manage"

    def test_registration_required_before_sign_in(self):
        with (
            patch.object(launcher, "start") as start,
            patch.object(launcher, "shortcut", return_value={"startup": True, "start_menu": True}) as links,
        ):
            for result in (
                dict(running=False, pid=42, conflicts=[]),
                dict(running=True, conflicts=[]),
                dict(running=True, pid=-1, conflicts=[]),
                dict(running=True, pid=42),
            ):
                start.return_value = result
                with self.assertRaisesRegex(ValueError, "verify"):
                    manager.enable_tray("startup")
            start.return_value = dict(running=True, pid=42, conflicts=["Ctrl+Alt+Space"])
            with self.assertRaisesRegex(ValueError, "Ctrl[+]Alt[+]Space"):
                manager.enable_tray("startup")
            start.return_value = dict(running=True, pid=42, conflicts=[])
            self.assertTrue(manager.enable_tray("start")["registered"])
            links.assert_not_called()
            self.assertTrue(manager.enable_tray("startup")["registered"])
            links.assert_called_once_with(True, True)
            links.return_value = {"start_menu": True, "startup": False}
            with self.assertRaisesRegex(ValueError, "verify"):
                manager.enable_tray("startup")

    def test_retry_checks_terminal_and_live_registration(self):
        launcher.folder().mkdir(parents=True)
        state = launcher.folder() / "status.json"
        state.write_text(json.dumps({"pid": 42, "conflicts": []}))
        with (
            patch.object(launcher, "endpoint", return_value=True),
            patch.object(launcher.shutil, "which", side_effect=[None, "wt.exe"]),
            patch.object(launcher, "shortcut") as links,
            patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "installed")),
            environment(LOCALAPPDATA=str(self.tmp)),
        ):
            with self.assertRaisesRegex(ValueError, "App execution aliases"):
                manager.enable_tray("startup")
            self.assertTrue(manager.enable_tray("start")["registered"])
            links.assert_not_called()

    def test_manager_tray_feedback(self):
        source = (ROOT / "_tools/Manager.ps1").read_text(encoding="utf8")
        command = source[source.index("function Finish-Task"):source.index("$timer.Add_Tick")]
        command += r"""
function Feedback($message) { $message }
function Check($code, $json) {
    try { Finish-Task @{kind='tray';process=@{ExitCode=$code};output=@{Result=$json}} }
    catch { $_.Exception.Message }
}
Check 1 '{"error":"Enable wt.exe in App execution aliases."}'
Check 0 '{}'
Check 0 '{"registered":true}'
"""
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=10, check=True,
        )
        error, incomplete, ready = result.stdout.strip().splitlines()
        self.assertIn("App execution aliases", error)
        self.assertIn("verify", incomplete)
        self.assertIn("registered", ready)


class Dashboard(Case):
    target = "tool/manage"

    def test_all_configured_shortcuts(self):
        root = self.tmp / "clone"
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        with patch.object(manager, "ROOT", root):
            self.assertEqual(manager.state()["shortcuts"], launcher.DEFAULTS)
            native.save(launcher.folder() / "keys.json", {"dropdown": "Ctrl+Shift+Y"})
            self.assertEqual(manager.state()["shortcuts"]["dropdown"], "Ctrl+Shift+Y")
        markup = ElementTree.parse(ROOT / "_tools/Manager.xaml")
        names = {e.get("Name") for e in markup.iter()}
        self.assertTrue({"MenuKey", "NewKey", "DropKey", "GitHubUser", "CodexUser"} <= names)

    def test_active_github_account_and_mismatch(self):
        native.save(native.local() / "machine.json", dict(github="saved-user"))
        with patch.object(setup, "github", return_value="live-user"):
            result = manager.service_status("github", show_account=True)
            self.assertEqual(result["account"], "@live-user")
            self.assertEqual(result["label"], "Mismatch")
            self.assertNotIn("live-user", json.dumps(manager.service_status("github")))

    def test_codex_account_is_read_only_and_limited_to_display_fields(self):
        with patch.object(manager, "CodexSession") as session:
            request = session.return_value.__enter__.return_value.request
            for account, label in (
                ({"type": "chatgpt", "email": "user@example.test", "token": "secret"}, "user@example.test"),
                ({"type": "apiKey", "apiKey": "secret"}, "API key"),
                (None, "Signed out"),
            ):
                request.return_value = {"account": account, "requiresOpenaiAuth": True}
                result = manager.service_status("codex", show_account=True)
                self.assertEqual(result.get("account", result["label"]), label)
                self.assertNotIn("secret", json.dumps(result))
                request.assert_called_once_with("account/read", {"refreshToken": False})
                request.reset_mock()
            request.side_effect = RuntimeError("private provider details")
            result = manager.service_status("codex", show_account=True)
            self.assertEqual(result["label"], "Unverified")
            self.assertNotIn("private", json.dumps(result))

    def test_account_transport_does_not_start_a_chat(self):
        import io
        import codex_stdio
        import worker_linear

        for linear in (False, True):
            reply = {"thread": {"id": "synthetic"}} if linear else {
                "account": {"type": "chatgpt", "email": "fixture@example.test", "extra": "secret"}
            }
            stream = b'{"id":1,"result":{}}\n{"method":"notification"}\n'
            stream += json.dumps({"id": 2, "result": reply}).encode() + b"\n"
            with (
                self.subTest(linear=linear),
                patch.object(codex_stdio, "locate", return_value="codex"),
                patch.object(subprocess, "Popen") as popen,
            ):
                process = popen.return_value
                process.stdout = io.BytesIO(stream)
                if linear:
                    with worker_linear.LinearSession() as client:
                        self.assertEqual(client.thread, "synthetic")
                else:
                    status = manager.service_status("codex")
                    self.assertEqual(status["label"], "Signed in")
                    self.assertNotIn("fixture@", json.dumps(status))
                    self.assertNotIn("secret", json.dumps(status))
                messages = [json.loads(c.args[0]) for c in process.stdin.write.call_args_list]
                self.assertEqual(
                    [m["method"] for m in messages],
                    ["initialize", "initialized", "thread/start" if linear else "account/read"],
                )
                process.stdin.close.assert_called_once()
                self.assertTrue(process.stdout.closed)
