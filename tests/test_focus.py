"""Exercise the desktop focus action with simulated Win32 transitions, without input."""

from pathlib import Path
import subprocess
import unittest


class Focus(unittest.TestCase):
    target = "tool/computer"

    def focus(self, transitions, *, denied=False):
        source = (Path(__file__).resolve().parents[1] / "_tools/Desktop.ps1").read_text(encoding="utf8")
        # Replace the native bindings and UI Automation lookup with a synthetic window.
        fixture = r"""
$ErrorActionPreference = 'Stop'
class RichyWindow {
    static [int] $Index = 0
    static [int[]] $Steps
    static [bool] IsIconic([IntPtr]$h) { return $false }
    static [bool] SetForegroundWindow([IntPtr]$h) { return $true }
    static [IntPtr] GetForegroundWindow() {
        $i = [Math]::Min([RichyWindow]::Index++, [RichyWindow]::Steps.Length - 1)
        return [IntPtr]([RichyWindow]::Steps[$i])
    }
}
$r = @{action='focus'; pid=42; hwnd=7}
$window = [pscustomobject]@{Current=@{ProcessId=42; NativeWindowHandle=7}}
$window | Add-Member ScriptMethod SetFocus { [RichyWindow]::Steps = @(7) }
function Respond($result) { if ($result.focused) { 'focused'; exit 0 }; exit 1 }
"""
        if denied:
            fixture = fixture.replace("return $true", "return $false")
        fixture += "[RichyWindow]::Steps = @(" + ",".join(map(str, transitions)) + ")\n"
        command = fixture + source[source.index("$handle = [IntPtr]"):].replace(
            "$window = $automation::FromHandle($handle)", ""
        )
        return subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=10,
        )

    def test_delayed_activation(self):
        result = self.focus([3, 3, 3, 3, 7])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("focused", result.stdout)

    def test_native_request_denied(self):
        result = self.focus([3], denied=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("focused", result.stdout)

    def test_foreground_changed(self):
        result = self.focus([3, 5], denied=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not the foreground", result.stderr)

    def test_focus_lost_immediately_after_activation(self):
        result = self.focus([3, 7, 7, 5])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not the foreground", result.stderr)

    def test_timeout(self):
        result = self.focus([3])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not the foreground", result.stderr)
