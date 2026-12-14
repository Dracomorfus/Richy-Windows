"""Opt-in interactive Windows tests. Run python tests/test_desktop.py from the checkout."""

import base64
import json
import os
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
        from unittest.mock import patch

        patcher = patch.dict(os.environ, {"RICHY_HOME": scratch.name, "RICHY_LOCAL": scratch.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_computer_use(self):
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

            def act(action, *args):
                return cli("computer", action, "--pid", str(proc.pid), "--hwnd", hwnd, *args)

            with self.assertRaisesRegex(RuntimeError, "Window changed"):
                cli("computer", "controls", "--pid", str(os.getpid()), "--hwnd", hwnd)
            self.assertTrue(act("focus")["focused"])
            controls = {c["id"] for c in act("controls")["controls"]}
            self.assertTrue({"Entry", "Save", "Second", "Result"} <= controls)
            self.assertNotIn("Hidden", controls)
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
