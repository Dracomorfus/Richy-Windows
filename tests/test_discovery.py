"""New tools must be usable from the same shell that installed them."""

import os
from fixture_environment import environment
from unittest.mock import patch

from test_workflow import Case, ROOT
import providers
import native


class Discovery(Case):
    target = "tool/setup"

    def test_stale_shell_and_new_registry_entries(self):
        original = self.tmp / "Current"
        machine = self.tmp / "New Tools"
        user = self.tmp / "New User Tools"
        for directory in (original, machine, user):
            directory.mkdir()
        paths = native.tool_paths(
            {"PATH": str(original)}, [str(machine), str(user), str(original), "relative", ""]
        )
        self.assertEqual(paths[:3], [str(original), str(machine), str(user)])
        self.assertNotIn("relative", paths)
        self.assertNotIn("", paths)
        self.assertEqual(paths.count(str(original)), 1)

    def test_windows_fallbacks(self):
        local = self.tmp / "Local"
        roaming = self.tmp / "Roaming"
        apps = self.tmp / "Program Files"
        env = {"LOCALAPPDATA": str(local), "APPDATA": str(roaming), "ProgramFiles": str(apps)}
        folders = [
            local / "Programs/GitHub CLI",
            apps / "GitHub CLI",
            local / "Programs/Git/cmd",
            local / "Microsoft/WinGet/Links",
            apps / "nodejs",
            roaming / "npm",
        ]
        for folder in folders:
            folder.mkdir(parents=True)
        self.assertTrue(set(map(str, folders)) <= set(native.tool_paths(env, [])))

    def test_manager_refreshes_after_install(self):
        script = (ROOT / "_tools/Manager.ps1").read_text()
        for action in ("tools", "deps"):
            self.assertIn("'" + action + "' { Update-RichyPath", script)
        self.assertNotIn("reopen Setup.cmd", script)

    def test_packaged_codex_when_powershell_missing_from_path(self):
        shell = self.tmp / "System32/WindowsPowerShell/v1.0/powershell.exe"
        shell.parent.mkdir(parents=True)
        shell.touch()
        package = self.tmp / "Windows Apps" / "Codex"
        binary = package / "app/resources/codex.exe"
        binary.parent.mkdir(parents=True)
        binary.touch()
        with (
            environment(SystemRoot=str(self.tmp)),
            patch.object(providers.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            run.return_value.stdout = str(package) + "\n"
            self.assertEqual(providers.packaged_codex(), str(binary))
            self.assertEqual(run.call_args.args[0][0], str(shell))
            binary.unlink()
            self.assertIsNone(providers.packaged_codex())

    def test_launch_environment_finds_the_same_cli(self):
        import harness

        exe = self.tmp / "Packaged App/resources/codex.exe"
        with environment(PATH=str(self.tmp), CODEX_THREAD_ID="old"):
            with patch.object(harness, "locate", return_value=str(exe)) as locate:
                args = ["codex", "--version"]
                child = harness.resolve_launch(args)
            self.assertEqual(args[0], str(exe))
            self.assertIn(str(exe.parent), child["PATH"].split(os.pathsep))
            self.assertNotIn("CODEX_THREAD_ID", child)
            self.assertEqual(os.environ["PATH"], str(self.tmp))
            locate.assert_called_once_with("codex")

    def test_interactive_launch_preserves_client_and_session(self):
        import harness

        for client in ("codex", "claude"):
            binary = str(self.tmp / "Client Folder" / (client + ".exe"))
            with (
                patch.object(native, "config", return_value={"github": "fixture"}),
                patch.object(harness.connections, "read", return_value={"provider": client}),
                patch.object(harness, "locate", return_value=binary),
                patch.object(harness, "run_session", return_value=0) as start,
                patch.object(os, "chdir"),
                self.assertRaises(SystemExit) as exit_,
            ):
                harness.launch()
            self.assertEqual(exit_.exception.code, 0)
            argv, env = start.call_args.args
            self.assertEqual(argv[0], binary)
            self.assertEqual(argv[-1], harness.START)
            if client == "claude":
                self.assertEqual(argv[1:3], ["--session-id", env["RICHY_CHAT_ID"]])

    def test_bundled_codex_needs_direct_start(self):
        import harness

        exe = str(self.tmp / "WindowsApps/OpenAI.Codex_fixture/app/resources/codex.exe")
        with (
            patch.object(harness, "locate", return_value=exe),
            patch.object(harness.subprocess, "run") as probe,
        ):
            probe.return_value.returncode = 0
            probe.return_value.stdout = "  --no-daemon\n     Run without the shared background server\n"
            argv = harness.command({"provider": "codex", "model": "example"})
            harness.resolve_launch(argv)
            self.assertEqual(argv[:4], [exe, "--no-daemon", "--model", "example"])
            self.assertEqual(argv[-1], harness.START)
            self.assertEqual(probe.call_args.args[0], [exe, "--help"])
            probe.reset_mock()
            worker = harness.command({"provider": "codex"}, worker=True)
            harness.resolve_launch(worker)
            self.assertNotIn("--no-daemon", worker)
            probe.assert_not_called()

    def launch_args(self, provider="codex"):
        import harness

        with (
            patch.object(harness.connections, "read", return_value=dict(provider=provider, model="demo")),
            patch.object(harness, "locate", return_value=provider),
            patch.object(harness, "run_session", return_value=0) as start,
            patch.object(harness, "require_opencode"),
            patch.object(os, "chdir"),
            self.assertRaises(SystemExit) as exit_,
        ):
            harness.launch()
        self.assertEqual(exit_.exception.code, 0)
        return start.call_args.args[0]

    def test_codex_review_only_for_new_interactive_chats(self):
        import harness

        profile = native.local() / "machine.json"
        machine = dict(github="fixture", home=str(self.data), name="Nova")
        with environment(RICHY_HOME=""):
            for disabled in ({}, {"codex_auto_review": False}, {"codex_auto_review": "false"}):
                native.save(profile, machine | disabled)
                self.assertEqual(
                    self.launch_args()[3:-1], ["--sandbox", "workspace-write", "--ask-for-approval", "on-request"]
                )
            native.save(profile, machine | {"codex_auto_review": True})
            args = self.launch_args()
            self.assertEqual(
                args[:-1], ["codex", "--model", "demo", "--approve-for-me", "--add-dir", str(self.data / "MCPFS")]
            )
            self.assertIn('"Nova"', args[-1])
            self.assertIn(r".\Richy.cmd resume", args[-1])
            worker = harness.command({"provider": "codex"}, worker=True)
            self.assertIn("exec", worker)
            for other in (worker, self.launch_args("claude"), self.launch_args("opencode")):
                self.assertNotIn("--approve-for-me", other)
                self.assertNotIn("--add-dir", other)

    def test_codex_never_adds_overrides_or_redirected_folders(self):
        native.save(
            native.local() / "machine.json",
            dict(github="fixture", home=str(self.data), name="Nova", codex_auto_review=True),
        )
        other = self.tmp / "Other"
        (other / "MCPFS").mkdir(parents=True)
        with environment(RICHY_HOME=str(other)):
            self.assertNotIn("--add-dir", self.launch_args())
        with environment(RICHY_HOME=""):
            folder = self.data / "MCPFS"
            folder.rmdir()
            with self.assertRaisesRegex(ValueError, "setup"):
                self.launch_args()
            self.directory_link(folder, other)
            self.assertNotIn("--add-dir", self.launch_args())
            self.data.rename(self.tmp / "Previous")
            self.directory_link(self.data, other)
            self.assertNotIn("--add-dir", self.launch_args())

    def test_older_bundles_and_standalone_clients(self):
        import harness

        for path in ("app/resources/codex.exe", "npm/codex.cmd", "bin/codex.exe"):
            exe = str(self.tmp / path)
            with (
                patch.object(harness, "locate", return_value=exe),
                patch.object(harness.subprocess, "run") as probe,
            ):
                probe.return_value.returncode = 0
                probe.return_value.stdout = "  --model\n" if path.startswith("app/") else "  --no-daemon\n"
                argv = harness.command({"provider": "codex"})
                harness.resolve_launch(argv)
                self.assertNotIn("--no-daemon", argv)
                self.assertEqual(probe.call_count, int(path.startswith("app/")))

    def test_empty_git_option_survives_fixture_cleanup(self):
        import subprocess
        import sys

        # Supply the empty option at process creation, as desktop agents do.
        env = os.environ.copy()
        index = int(env.get("GIT_CONFIG_COUNT") or "0")
        env["GIT_CONFIG_COUNT"] = str(index + 1)
        env[f"GIT_CONFIG_KEY_{index}"] = "richy.fixture"
        env[f"GIT_CONFIG_VALUE_{index}"] = ""
        probe = """
import subprocess, sys
sys.path.insert(0, sys.argv[1])
from fixture_environment import environment
with environment(RICHY_HOME='test-only'):
    pass
print(subprocess.check_output(['git', 'config', '--get', 'richy.fixture']).strip() == b'')
"""
        result = subprocess.run(
            [sys.executable, "-c", probe, str(ROOT / "tests")],
            cwd=self.tmp,
            env=env,
            capture_output=True,
            timeout=20,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr[-300:])
        self.assertEqual(result.stdout.strip(), b"True")
