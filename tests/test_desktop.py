"""Opt-in interactive Windows tests. Run python tests/test_desktop.py from the checkout."""

import base64
import json
import os
from fixture_environment import FocusInterrupted, environment
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
LIVE = sys.platform == "win32" and (__name__ == "__main__" or os.getenv("RICHY_DESKTOP_TEST") == "1")

# WPF exposes stable automation IDs and the same UIA patterns as a real desktop app.
FORM = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework
[xml]$xaml = @'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 Width="420" Height="290" WindowStartupLocation="CenterScreen">
 <StackPanel Margin="16">
  <TextBox AutomationProperties.AutomationId="Entry" Margin="4" />
  <PasswordBox AutomationProperties.AutomationId="Hidden" Margin="4" />
  <ListBox Margin="4">
   <ListBoxItem AutomationProperties.AutomationId="First">First</ListBoxItem>
   <ListBoxItem AutomationProperties.AutomationId="Second">Second</ListBoxItem>
  </ListBox>
  <Button AutomationProperties.AutomationId="Save" Margin="4">Save</Button>
  <TextBlock AutomationProperties.AutomationId="Result" Margin="4">Waiting</TextBlock>
 </StackPanel>
</Window>
'@
$form = [Windows.Markup.XamlReader]::Load([Xml.XmlNodeReader]::new($xaml))
$form.Title = $env:RICHY_TEST_TITLE
$fields = $form.Content.Children
$fields[3].Add_Click({
  $fields[4].Text = $fields[0].Text + ' / ' + $fields[2].SelectedItem.Content
})
$form.Add_ContentRendered({ [void]$form.Activate() })
[void]$form.ShowDialog()
"""

EXPLORER = r"""
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject Shell.Application
$deadline = (Get-Date).AddSeconds(15)
do {
  foreach ($w in $shell.Windows()) {
    if ($w.Document.Folder.Self.Path -ne (Split-Path $env:RICHY_TEST_FILE)) {continue}
    $items = @($w.Document.SelectedItems())
    if ($items.Count -eq 1 -and $items[0].Path -eq $env:RICHY_TEST_FILE) {
      Write-Output $items[0].Name
      if ([string]$w.HWND -notin ($env:RICHY_EXISTING -split ',')) { $w.Quit() }
      exit 0
    }
  }
  Start-Sleep -Milliseconds 200
} while ((Get-Date) -lt $deadline)
throw 'Expected the temporary fixture to be selected in Explorer.'
"""


def powershell(code):
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-STA", "-Command", code]


def mcp_windows():
    requests = [
        {
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "desktop-test", "version": "1"},
            },
        },
        {"method": "notifications/initialized"},
        {
            "id": 2,
            "method": "tools/call",
            "params": {"name": "computer_use", "arguments": {"action": "windows"}},
        },
    ]
    lines = "".join(json.dumps(dict(m, jsonrpc="2.0")) + "\n" for m in requests)
    result = subprocess.run(
        [sys.executable, str(ROOT / "richy.py"), "mcp", "--desktop"],
        input=lines,
        capture_output=True,
        encoding="utf-8",
        timeout=45,
        cwd=ROOT,
        check=True,
    )
    hello, answer = map(json.loads, result.stdout.splitlines())
    if hello["id"] != 1 or "tools" not in hello["result"]["capabilities"] or answer["id"] != 2:
        raise RuntimeError("Unexpected MCP handshake")
    if answer["result"].get("isError"):
        raise RuntimeError(answer["result"]["content"][0]["text"])
    return json.loads(answer["result"]["content"][0]["text"])["windows"]


def cli(*args):
    result = subprocess.run(
        [sys.executable, str(ROOT / "richy.py"), *args],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        timeout=40,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[:500])
    return json.loads(result.stdout)


@unittest.skipUnless(LIVE, "Requires an unlocked interactive Windows test session")
class Desktop(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.enterContext(environment(RICHY_HOME=scratch.name, RICHY_LOCAL=scratch.name))

    def test_computer_use(self):
        print("Keep the Windows desktop unlocked and idle during the input test.", file=sys.stderr)
        title = "Richy fixture " + uuid4().hex
        proc = subprocess.Popen(powershell(FORM), env=dict(os.environ, RICHY_TEST_TITLE=title))
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                self.assertIsNone(proc.poll(), "The WPF fixture exited early")
                match = [
                    w
                    for w in cli("computer", "windows")["windows"]
                    if w["title"] == title and w["pid"] == proc.pid
                ]
                if match:
                    break
                time.sleep(0.25)
            else:
                self.fail("The dedicated fixture was not visible")
            hwnd = str(match[0]["hwnd"])
            self.assertTrue(
                any(
                    w["pid"] == proc.pid and str(w["hwnd"]) == hwnd and w["title"] == title
                    for w in mcp_windows()
                )
            )

            focused = False

            def act(action, *args):
                try:
                    return cli("computer", action, "--pid", str(proc.pid), "--hwnd", hwnd, *args)
                except RuntimeError as exc:
                    refusal = "Target is not the foreground window. Inspect windows and focus first."
                    if not focused or refusal not in " ".join(str(exc).split()):
                        raise
                    # Never retry input or include the text being entered in the receipt.
                    step = f"{action} {args[1]}" if args and args[0] in ("--id", "--key") else action
                    raise FocusInterrupted(step) from None

            with self.assertRaisesRegex(RuntimeError, "Window changed"):
                cli("computer", "controls", "--pid", str(os.getpid()), "--hwnd", hwnd)
            controls = {c["id"] for c in act("controls")["controls"]}
            self.assertTrue({"Entry", "Save", "Second", "Result"} <= controls)
            self.assertNotIn("Hidden", controls)
            # Inspect first, then focus immediately before interacting with the fixture.
            self.assertTrue(act("focus")["focused"])
            focused = True
            act("focus_control", "--id", "Entry")
            self.assertEqual(act("key", "--key", "tab")["sent"], "tab")
            text = "Résumé " + uuid4().hex[:6]
            act("set_value", "--id", "Entry", "--text", text)
            self.assertEqual(act("value", "--id", "Entry")["value"], text)
            act("select", "--id", "Second")
            act("invoke", "--id", "Save")
            results = [c["name"] for c in act("controls")["controls"] if c["id"] == "Result"]
            self.assertEqual(results, [text + " / Second"])
            capture = act("screenshot")
            self.assertGreater(capture["width"] * capture["height"], 10000)
            self.assertTrue(base64.b64decode(capture["png"]).startswith(b"\x89PNG\r\n\x1a\n"))
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)

    def test_manager_setup_and_return(self):
        """Render both real WPF views against a disposable local profile, with no external actions."""
        self.target = "tool/manage"
        source = (ROOT / "_tools/Manager.ps1").read_text(encoding="utf8")
        event = "$win.Add_ContentRendered({ Inspect-PC })"
        self.assertIn(event, source)
        fixture = r"""
# Simulate only the external probes. Exercise the real refresh and tab handlers.
function New-ManagerJob($kind, $line) {
    if ($line -notin 'Richy.cmd manage --status github --show-account','Richy.cmd manage --status codex --show-account','Richy.cmd manage --status langfuse','Richy.cmd manage --status vm') {
        throw 'Unexpected external request'
    }
    $value = switch ($kind) {
        'github' { '{"label":"Connected","detail":"Verified fixture","tone":"good","account":"@active"}' }
        'codex' { '{"label":"Signed in","detail":"ChatGPT","tone":"good","account":"user@example.test"}' }
        'langfuse' { '{"label":"Off","detail":"Tracing disabled","tone":"neutral"}' }
        'vm' { '{"label":"Paused","detail":"Paused fixture","tone":"neutral"}' }
    }
    $process = [pscustomobject]@{HasExited=($kind -ne 'vm');ExitCode=0}
    $process | Add-Member ScriptMethod Dispose {}
    return @{kind=$kind;process=$process;output=@{Result=$value}}
}
$win.Add_ContentRendered({
    try {
        $script:prefs = @{ready=$false;provider='codex';model='';folder=$env:RICHY_HOME;github='';name='Richy';initial='R';ask_name=$true}
        Show-Profile
        Refresh-Status
        Update-Checks
        if ($ui.Identity.Text -notlike '*@active*' -or $ui.ClientIdentity.Text -notlike '*user@example.test*') { throw 'Missing setup identities' }
        if (!$ui.Form.IsVisible -or !$ui.Install.IsChecked) { throw 'Missing first-run form' }
        if (!$ui.Naming.IsVisible -or $ui.NameActions.IsVisible -or (Request).name -ne 'Richy') { throw 'Missing name prompt' }
        $ui.DisplayName.Text = 'nova'
        if ($ui.Monogram.Text -cne 'N' -or (Request).name -ne 'nova' -or !$win.Icon) { throw 'Missing preview' }
        $script:prefs.ready=$true
        Show-Profile
        if (!$ui.NameActions.IsVisible -or $ui.CancelName.Content -ne 'Keep Richy') { throw 'Missing upgrade choice' }
        $script:prefs.ready=$false
        Show-Profile
        $ui.Provider.SelectedIndex = 3
        if ($ui.Format.Text -notlike '*xai/grok*') { throw 'Missing model hint' }
        $script:prefs = @{ready=$true;provider='claude';model='sonnet';folder=$env:RICHY_HOME;github='fixture';name='Nova';initial='N';ask_name=$false}
        Show-Profile
        $win.UpdateLayout()
        $script:prefs.shortcuts = @{menu='Ctrl+Alt+Space';new='Ctrl+Alt+Shift+R';dropdown='Ctrl+Alt+Backtick'}
        Show-Profile
        if (!$ui.Dashboard.IsVisible -or $ui.Selected.Text -notlike '*sonnet*') { throw 'Dashboard missing' }
        $click = [Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent)
        if ($win.Title -ne 'Nova for Windows' -or $ui.Launch.Content -ne 'Start Nova') { throw 'Incorrect label' }
        if ($ui.Settings.Items.Count -ne 3 -or !$ui.Launch.IsVisible) { throw 'Missing workspace tab' }
        $ui.Refresh.RaiseEvent($click)
        if ($ui.Refresh.IsEnabled -or !$ui.Body.IsEnabled) { throw 'Refresh should only disable itself' }
        Update-Checks
        if ($ui.Refresh.IsEnabled -or $ui.GitHubStatus.Text -ne 'Connected' -or
            $ui.VmStatus.Text -notlike 'Checking*') { throw 'Slow VM blocked independent checks' }
        $checks.vm.process.HasExited = $true
        Update-Checks
        if (!$ui.Refresh.IsEnabled -or $ui.GitHubStatus.Text -ne 'Connected' -or
            $ui.LangfuseStatus.Text -ne 'Off' -or $ui.VmStatus.Text -ne 'Paused') { throw 'Incorrect indicators' }
        if ($ui.CodexUser.Text -ne 'user@example.test' -or $ui.GitHubUser.Text -ne '@active') { throw 'Missing active accounts' }
        $win.Width = $win.MinWidth
        $ui.VmCard.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        $win.UpdateLayout()
        if (!$ui.Account.IsVisible -or !$ui.SignIn.IsVisible -or $ui.VmDetail.Text -ne 'Paused fixture') { throw 'Missing details' }
        if ($ui.Account.Foreground -ne $win.Resources['Ink']) { throw 'Tab focus changed content contrast' }
        $ui.Refresh.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        $checks.vm.output.Result = 'invalid'
        $checks.vm.process.HasExited = $true
        Update-Checks
        if ($ui.VmStatus.Text -ne 'Unverified' -or $ui.GitHubStatus.Text -ne 'Connected') { throw 'Stale result' }
        $ui.Settings.SelectedIndex = 2
        $win.UpdateLayout()
        if (!$ui.DropKey.IsVisible -or $ui.DropKey.Text -notlike 'Ctrl+Alt+Backtick*' -or $ui.DropKey.ActualWidth -le 0) { throw 'Missing drop-down shortcut' }
        if (!$ui.Tray.IsVisible -or !$ui.Remove.IsVisible -or !$ui.Startup.IsVisible) { throw 'Missing tray options' }
        Finish-Task @{kind='tray'; process=@{ExitCode=0}; output=@{Result='{"registered":true}'}}
        if ($ui.Status.Text -notlike '*registered*') { throw 'Unverified tray message' }
        try {
            Finish-Task @{kind='startup'; process=@{ExitCode=1}; output=@{Result='{"error":"Enable wt.exe in App execution aliases."}'}}
        } catch { Feedback $_.Exception.Message $true }
        if ($ui.Status.Text -notlike '*App execution aliases*') { throw 'Missing Terminal repair' }
        foreach ($key in 'GitHub','Langfuse','Vm') {
            if (!$ui[$key+'Card'].IsVisible -or $ui[$key+'Status'].ActualWidth -le 0) { throw 'Hidden status' }
        }
        $ui.Settings.SelectedIndex = 0
        $win.UpdateLayout()
        $ui.Rename.RaiseEvent($click)
        $ui.ResetName.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        if ($ui.Monogram.Text -ne 'R') { throw 'Default not restored' }
        $ui.CancelName.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        if ($ui.Monogram.Text -ne 'N' -or !$ui.Dashboard.IsVisible) { throw 'Cancel changed name' }
        $ui.Edit.RaiseEvent($click)
        if ($ui.Install.IsChecked -or (Request).provider -ne 'claude') { throw 'Incorrect saved selection' }
        $ui.Model.Text = 'temporary'
        $ui.Cancel.RaiseEvent([Windows.RoutedEventArgs]::new([Windows.Controls.Button]::ClickEvent))
        if ($ui.Selected.Text -notlike '*sonnet*') { throw 'Cancel changed settings' }
        [Console]::WriteLine('manager-ok')
    } catch { [Console]::Error.WriteLine($_.Exception.Message) } finally { $win.Close() }
})
"""
        result = subprocess.run(
            powershell(source.replace(event, fixture)), cwd=ROOT, capture_output=True, timeout=30
        )
        self.assertIn(b"manager-ok", result.stdout, result.stderr[:400])

    def test_launcher_shortcuts(self):
        """Use real WScript links with both known folders redirected to the test directory."""
        self.target = "tool/launcher"
        text = (ROOT / "_tools/Links.ps1").read_text(encoding="utf8")
        for folder in ("Programs", "Startup"):
            source = "([Environment]::GetFolderPath('" + folder + "'))"
            self.assertIn(source, text)
            text = text.replace(source, "$env:RICHY_LOCAL")
        self.assertNotIn("GetFolderPath", text)
        # Exercise real shortcut activation and repeated Git lookups without opening a tray at sign-in.
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        self.assertTrue(pythonw.is_file(), "Shortcut tests require pythonw.exe")
        subprocess.run(["git", "init", "-q", str(self.folder)], check=True)
        (self.folder / "connections.py").write_bytes((ROOT / "_tools/connections.py").read_bytes())
        probe = self.folder / "settings probe.py"
        probe.write_text("""
from pathlib import Path
import sys
import connections

folder = Path(__file__).resolve().parent
result = folder / sys.argv[1]
try:
    for _ in range(10):
        if connections.settings_file(folder).resolve() != (folder / ".git/richy-settings.json").resolve():
            raise ValueError("Wrong Git settings path")
    outcome = "ok"
except Exception as exc:
    outcome = str(exc)
temp = result.with_suffix(".tmp")
temp.write_text(outcome, encoding="utf8")
temp.replace(result)
""", encoding="utf8")
        entry = dict(
            root=str(ROOT), python=str(pythonw), owner="fixture",
            menu=subprocess.list2cmdline([str(probe), "menu"]),
            start=subprocess.list2cmdline([str(probe), "start"]),
        )

        def invoke(**values):
            return subprocess.run(
                powershell(text),
                input=json.dumps({**entry, **values}),
                capture_output=True,
                timeout=20,
                encoding="utf8",
                errors="replace",
            )

        menu = self.folder / "Richy.lnk"
        login = self.folder / "Richy tray.lnk"
        self.assertEqual(invoke(install=True, startup=True).returncode, 0)
        self.assertTrue(menu.is_file() and login.is_file())
        for link, name in ((login, "start"), (menu, "menu")):
            result = self.folder / name
            os.startfile(link)
            deadline = time.monotonic() + 20
            while not result.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertTrue(result.is_file(), f"{name} shortcut did not complete")
            self.assertEqual(result.read_text(encoding="utf8"), "ok")
        self.assertNotEqual(invoke(install=False, owner="other", startup=False).returncode, 0)
        self.assertTrue(menu.is_file() and login.is_file())
        icon = self.folder / "letter.ico"
        rename = dict(previous="Richy", name="Nova", initial="N", icon=str(icon))
        self.assertEqual(invoke(**rename).returncode, 0)
        self.assertFalse(menu.exists() or login.exists())
        self.assertTrue((self.folder / "Nova (Richy).lnk").is_file())
        self.assertTrue((self.folder / "Nova (Richy) tray.lnk").is_file())
        self.assertEqual(icon.read_bytes()[:4], b"\0\0\1\0")
        self.assertEqual(invoke(previous="Nova", name="Richy", initial="R", icon=str(self.folder / "r.ico")).returncode, 0)
        self.assertNotEqual(icon.read_bytes(), (self.folder / "r.ico").read_bytes())
        self.assertEqual(invoke(install=True, startup=False).returncode, 0)
        self.assertTrue(menu.is_file() and not login.exists())
        self.assertEqual(invoke(install=False, startup=False).returncode, 0)
        self.assertFalse(menu.exists())

    def temporary_tray(self):
        """Only the temporary clone and data home participate. No clients, links or sign-ins."""
        import shutil

        self.target = "tool/launcher"
        repo = self.folder / "Trial project"
        tools = repo / "_tools"
        tools.mkdir(parents=True)
        for name in (
            "launcher.py",
            "native.py",
            "connections.py",
            "Launcher.xaml",
            "Launcher.ps1",
            "Launcher.cs",
            "Monogram.cs",
        ):
            shutil.copyfile(ROOT / "_tools" / name, tools / name)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        data = self.folder / "Data"
        (data / "MCPFS").mkdir(parents=True)
        (self.folder / "machine.json").write_text(json.dumps(dict(home=str(data), github="fixture", name="Nova")))
        env = dict(os.environ, RICHY_HOME=str(data), CODEX_HOME=str(self.folder / "codex"))

        def tray(action):
            proc = subprocess.run(
                [sys.executable, str(tools / "launcher.py"), action],
                cwd=repo,
                capture_output=True,
                timeout=35,
                encoding="utf8",
                env=env,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            return json.loads(proc.stdout)

        return repo, tray

    def test_dropdown_reuses_terminal(self):
        """Exercise the actual hotkey handler without typing into a desktop or opening a model."""
        import ctypes
        from ctypes import wintypes

        repo, tray = self.temporary_tray()
        (repo / "richy.py").write_text("""
from pathlib import Path
import os, time
root = Path(__file__).resolve().parent
(root / f"session-{os.getpid()}").touch()
print("Disposable drop-down test")
for _ in range(900):
    if (root / "done").exists():
        break
    time.sleep(0.1)
""", encoding="utf8")
        user = ctypes.windll.user32
        user.FindWindowW.restype = wintypes.HWND

        def wait_for(check, message):
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                result = check()
                if result:
                    return result
                time.sleep(0.1)
            self.fail(message)

        try:
            self.assertTrue(tray("dropdown")["running"])
            identity = next((self.folder / "launcher").glob("*/status.json")).parent.name
            title = "Nova Drop-down " + identity[-6:]
            original = wait_for(
                lambda: user.FindWindowW("CASCADIA_HOSTING_WINDOW_CLASS", title),
                "Missing dedicated test window",
            )
            hwnd = wintypes.HWND(original)
            sessions = lambda: set(repo.glob("session-*"))
            initial = wait_for(sessions, "The test client did not start")
            self.assertEqual(len(initial), 1)
            time.sleep(0.5)
            # A display-name change restarts the tray and makes the original title obsolete.
            self.assertFalse(tray("stop")["running"])
            machine = self.folder / "machine.json"
            machine.write_text(json.dumps({**json.loads(machine.read_text()), "name": "Sage"}))
            pid = tray("start")["pid"]
            receiver = wintypes.HWND(user.FindWindowW(None, identity))
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(receiver, ctypes.byref(owner))
            self.assertEqual(owner.value, pid)
            self.assertEqual(user.FindWindowW("CASCADIA_HOSTING_WINDOW_CLASS", title), original)
            user.ShowWindowAsync(hwnd, 6)
            wait_for(lambda: user.IsIconic(hwnd), "Original window did not minimize")
            # WM_HOTKEY, drop-down ID, Ctrl+Alt+Backtick. Address only this test tray.
            self.assertTrue(user.PostMessageW(receiver, 0x0312, 3, (192 << 16) | 3))
            wait_for(lambda: not user.IsIconic(hwnd) or sessions() != initial, "Original did not restore")
            self.assertEqual(len(sessions()), 1, "Shortcut launched a duplicate terminal")
            self.assertEqual(sessions(), initial)
            self.assertTrue(user.IsWindowVisible(hwnd) and not user.IsIconic(hwnd))
        finally:
            (repo / "done").touch()
            self.assertFalse(tray("stop")["running"])
            time.sleep(0.6)

    def test_tray_and_model_menu(self):
        _, tray = self.temporary_tray()
        try:
            info = tray("menu")
            self.assertTrue(info["running"])
            pid = info["pid"]
            # Tool windows may have a hidden owner and no MainWindowHandle.
            import ctypes
            from ctypes import wintypes

            user = ctypes.windll.user32
            user.FindWindowExW.restype = wintypes.HWND
            for _ in range(60):
                handle = None
                owner = wintypes.DWORD()
                while True:
                    handle = user.FindWindowExW(None, wintypes.HWND(handle), None, "Nova")
                    if not handle:
                        break
                    user.GetWindowThreadProcessId(wintypes.HWND(handle), ctypes.byref(owner))
                    if owner.value == pid and user.IsWindowVisible(wintypes.HWND(handle)):
                        break
                if handle:
                    break
                time.sleep(0.15)
            self.assertTrue(handle, "No visible menu for this launcher process")

            def expect_controls(expected):
                # A visible WPF window can precede the layout of the requested view.
                deadline = time.monotonic() + 8
                while True:
                    out = cli("computer", "controls", "--pid", str(pid), "--hwnd", str(handle))
                    visible = {c["id"] for c in out["controls"] if not c["offscreen"]}
                    if expected <= visible:
                        labels = {c["id"]: c["name"] for c in out["controls"]}
                        self.assertEqual(labels["DisplayName"], "Nova")
                        self.assertEqual(labels["Monogram"], "N")
                        return
                    if time.monotonic() >= deadline:
                        self.fail(f"Missing visible tray controls: {sorted(expected - visible)}")
                    time.sleep(0.15)

            expect_controls({"NewChat", "DropChat", "Choose", "Workspace"})
            self.assertEqual(tray("models")["pid"], pid)
            expect_controls({"Provider", "Model", "SaveModel"})
        finally:
            self.assertFalse(tray("stop")["running"])
            time.sleep(0.6)

    def test_show_reveal(self):
        file = self.folder / "Richy fixture.txt"
        file.write_text("Synthetic selection", encoding="utf-8")
        existing = subprocess.check_output(
            powershell(
                "((New-Object -ComObject Shell.Application).Windows() | ForEach-Object { $_.HWND }) -join ','"
            ),
            text=True,
            timeout=15,
        ).strip()
        self.assertTrue(cli("show", "reveal", str(file))["requested_open"])
        name = subprocess.check_output(
            powershell(EXPLORER),
            timeout=25,
            text=True,
            env=dict(os.environ, RICHY_TEST_FILE=str(file), RICHY_EXISTING=existing),
        )
        self.assertIn(name.strip(), {file.stem, file.name})


if __name__ == "__main__":
    unittest.main(verbosity=2)
