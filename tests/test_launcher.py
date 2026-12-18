"""Hotkeys and preferences are exercised without registering on the test host."""

import json
from fixture_environment import environment
from pathlib import Path
import subprocess
from unittest.mock import patch
import xml.etree.ElementTree as ET

from test_workflow import Case, ROOT
import launcher
import connections


class Launcher(Case):
    target = "tool/launcher"

    def test_default_routes_and_rebinding(self):
        keys = launcher.hotkeys({})
        self.assertEqual(keys["new"]["id"], 2)
        self.assertEqual(keys["dropdown"]["key"], 192)
        self.assertEqual(keys["menu"]["mods"], 3)
        self.assertEqual(launcher.hotkeys({"new": "shift+alt+g"})["new"]["label"], "Alt+Shift+G")
        for bad in (
            "Alt+Space",
            "Shift+Shift+Y",
            "Ctrl+Alt+F12",
            "Win+Ctrl+H",
            "Ctrl+Alt+Tab",
            "Ctrl+Alt+R;exit",
            "alt+ctrl+space",
        ):
            with self.assertRaises(ValueError):
                launcher.hotkeys({"new": bad})

    def test_terminal_calls_existing_engine(self):
        folder = Path("Personal Projects") / "Richy"
        normal, drop = [launcher.command(mode, "wt.exe", "python.exe", folder) for mode in (False, True)]
        for entry in (normal, drop):
            self.assertIn("-w new ", entry["args"])
            self.assertIn("--suppressApplicationTitle", entry["args"])
            self.assertTrue(entry["args"].endswith('richy.py" start'))
            self.assertNotIn("cmd.exe", entry["args"])
        self.assertNotIn("-f ", normal["args"])
        self.assertIn("-f new-tab", drop["args"])
        self.assertNotEqual(drop["title"], normal["title"])
        with self.assertRaises(ValueError):
            launcher.command(True, "wt.exe", "python.exe", Path("bad;folder"))

    def test_saved_selector_respects_workflow(self):
        root = self.tmp / "clone"
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        with patch.object(launcher, "ROOT", root):
            connections.save(root, dict(tracker="linear", slots=3, langfuse=False))
            self.assertEqual(launcher.choose("claude", "sonnet"), dict(provider="claude", model="sonnet"))
            with self.assertRaises(ValueError):
                launcher.choose("grok", "default")
            self.assertEqual(launcher.profile()["provider"], "claude")
            launcher.choose("grok", "xai/grok-fixture")
            launcher.choose("opencode", "test/model")
            self.assertEqual(launcher.choose("codex", ""), dict(provider="codex", model="default"))
            self.assertEqual(connections.read(root), dict(tracker="linear", slots=3, langfuse=False))

    def test_local_model_suggestions(self):
        with environment(CODEX_HOME=str(self.tmp)):
            self.assertEqual(launcher.cached_models(), [])
            file = self.tmp / "models_cache.json"
            file.write_text(
                json.dumps(
                    {
                        "models": [
                            {"slug": "hidden", "visibility": "hide"},
                            {"slug": "demo", "visibility": "list"},
                            {"slug": "demo", "visibility": "list"},
                        ]
                    }
                )
            )
            self.assertEqual(launcher.cached_models(), ["demo"])
            file.write_text("{")
            self.assertFalse(launcher.cached_models())

    def test_markup_names_and_shortcut_controls(self):
        view = ET.parse(ROOT / "_tools/Launcher.xaml")
        names = {element.get("{http://schemas.microsoft.com/winfx/2006/xaml}Name") for element in view.iter()}
        self.assertFalse(
            {"NewChat", "DropChat", "Choose", "Model", "Provider", "SaveModel", "Workspace", "CloseMenu"}
            - names
        )
        self.assertIn("configure", self.cli("launcher", "--help"))

    def test_sign_in_shortcut_is_opt_in(self):
        with (
            patch.object(
                launcher.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "{}")
            ) as ps,
            patch.object(Path, "exists", return_value=True),
        ):
            launcher.shortcut(True, False)
            request = json.loads(ps.call_args.kwargs["input"])
            self.assertFalse(request["startup"])
            self.assertTrue(request["menu"].endswith(" menu"))
            self.assertTrue(request["start"].endswith(" start"))
            launcher.shortcut(False, False)
            self.assertFalse(json.loads(ps.call_args.kwargs["input"])["install"])

    def test_missing_terminal_and_disabled_alias(self):
        for package, state, repair in (
            ("missing", "missing_package", "winget.exe install --id Microsoft.WindowsTerminal"),
            ("installed", "missing_alias", "App execution aliases"),
            ("", "unknown", "Could not check"),
        ):
            with (
                self.subTest(package=package),
                environment(LOCALAPPDATA=str(self.tmp)),
                patch.object(launcher, "endpoint", return_value=False),
                patch.object(launcher, "config", return_value={"github": "test"}),
                patch.object(launcher.shutil, "which", return_value=None),
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, package)) as ps,
                patch.object(subprocess, "Popen") as start,
            ):
                with self.assertRaisesRegex(ValueError, repair):
                    launcher.start("start")
                self.assertEqual(launcher.status()["terminal"]["state"], state)
                self.assertIn("Get-AppxPackage", ps.call_args.args[0][-1])
                start.assert_not_called()

    def test_terminal_path_and_probe_failure(self):
        with (
            environment(LOCALAPPDATA=str(self.tmp)),
            patch.object(launcher, "endpoint", return_value=False),
            patch.object(launcher.shutil, "which", return_value=None) as which,
            patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("powershell", 6)) as ps,
        ):
            self.assertEqual(launcher.status()["terminal"]["state"], "unknown")
            alias = self.tmp / "Microsoft/WindowsApps/wt.exe"
            alias.parent.mkdir(parents=True)
            alias.touch()
            self.assertEqual(launcher.status()["terminal"]["state"], "missing_path")
            which.return_value = str(alias)
            self.assertEqual(launcher.status()["terminal"]["state"], "ready")
            ps.assert_called_once()

    def test_windowless_settings_lookup(self):
        # Model pythonw on any host. A Git process attached to a closing console is interrupted.
        flag = 0x08000000
        directory = self.tmp / "Git common dir"

        def lookup(command, **options):
            if not options.get("creationflags", 0) & flag:
                return subprocess.CompletedProcess(command, 0xC000013A, "")
            return subprocess.CompletedProcess(command, 0, str(directory) + "\n")

        with (
            patch.object(subprocess, "CREATE_NO_WINDOW", flag, create=True),
            patch.object(subprocess, "run", side_effect=lookup),
        ):
            self.assertEqual(connections.settings_file(self.tmp), directory / "richy-settings.json")

    def test_interrupted_git_is_not_an_invalid_checkout(self):
        for code in (0xC000013A, 0xC000013A - 2**32):
            with (
                self.subTest(code=code),
                patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], code, "")),
                self.assertRaisesRegex(ValueError, "interrupted"),
            ):
                connections.settings_file(self.tmp)

    def test_shortcut_settings_in_clone_and_linked_worktree(self):
        repo, linked = self.tmp / "main checkout", self.tmp / "linked checkout"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.test",
             "commit", "--allow-empty", "-qm", "Initial"],
            cwd=repo, check=True,
        )
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(linked)], cwd=repo, check=True)
        for path in (repo, linked):
            with self.subTest(path=path), patch.object(subprocess, "run", wraps=subprocess.run) as run:
                settings = connections.settings_file(path)
                self.assertEqual(settings.resolve(), (repo / ".git/richy-settings.json").resolve())
                self.assertEqual(run.call_args.kwargs.get("creationflags", 0),
                                 getattr(subprocess, "CREATE_NO_WINDOW", 0))
        with self.assertRaisesRegex(ValueError, "Git clone"):
            connections.settings_file(self.tmp)

    def test_dropdown_survives_title_changes_and_tray_restart(self):
        source = (ROOT / "_tools/Launcher.ps1").read_text(encoding="utf8")
        code = source[source.index("$timer=[Windows.Threading.DispatcherTimer]"):source.index("function Action(")]
        fixture = r"""
$ErrorActionPreference='Stop'
class RichyKeys {
    static [IntPtr] $Match = 41
    static [string] $Owner = 'terminal-1'
    static [int] $Minimized = 0
    static [IntPtr] Terminal([string]$title) { return [RichyKeys]::Match }
    static [string] TerminalOwner([IntPtr]$h) { return [RichyKeys]::Owner }
    static [IntPtr] GetForegroundWindow() { return [IntPtr]41 }
    static [bool] IsIconic([IntPtr]$h) { return $false }
    static [bool] ShowWindowAsync([IntPtr]$h, [int]$mode) {
        if ($mode -eq 6) { [RichyKeys]::Minimized++ }
        return $true
    }
}
$cfg = @{status=(Join-Path $env:RICHY_LOCAL 'status.json');dropdown=@{title='Test'}}
$script:pending = $false
$script:launched = 0
function Launch-Chat($entry) { $script:launched++ }
function Hide-Menu($restore) {}
"""
        # Keep the tray's actual lookup, startup polling and toggle logic, without sending input.
        code = code.replace("[Windows.Threading.DispatcherTimer]::new()", "[pscustomobject]@{}" + r"""
$timer | Add-Member NoteProperty Interval $null
$timer | Add-Member ScriptMethod Add_Tick { param($handler) $script:tick=$handler }
$timer | Add-Member ScriptMethod Start {}
$timer | Add-Member ScriptMethod Stop {}
""")
        check = r"""
function Show-Chat($h) { $script:shown=$h }
[RichyKeys]::Match=[IntPtr]::Zero
Toggle-Chat
Toggle-Chat
if ($launched -ne 1) { throw 'Concurrent launch' }
[RichyKeys]::Match=[IntPtr]41
. $tick
if ($shown -ne 41) { throw 'First window not located' }
[RichyKeys]::Match=[IntPtr]::Zero
Toggle-Chat
if ($launched -ne 1 -or [RichyKeys]::Minimized -ne 1) { throw 'Lost window after title change' }
"""
        restart = r"""
Toggle-Chat
if ($launched -ne 1 -or [RichyKeys]::Minimized -ne 2) { throw 'Lost window on tray restart' }
[RichyKeys]::Owner='different-process'
Toggle-Chat
if ($launched -ne 2 -or [RichyKeys]::Minimized -ne 2) { throw 'Reused stale handle' }
"""
        launcher.local().mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", fixture + code + check + code + restart],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
