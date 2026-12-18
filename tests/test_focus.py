"""Exercise the desktop focus action with simulated Win32 transitions, without input."""

from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_tools"))


class Focus(unittest.TestCase):
    target = "tool/computer"

    def focus(self, transitions, *, denied=False, action="focus"):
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
        if action == "key":
            send = "[Windows.Forms.SendKeys]::SendWait($keymap[$r.key])"
            self.assertIn(send, source)
            source = source.replace(send, "throw 'Unexpected key dispatch'")
            fixture = fixture.replace("action='focus'", "action='key'; key='tab'")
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

    def test_input_refused_when_foreground_changes_before_tab(self):
        # With another window in front the guard must stop before reaching SendKeys.
        result = self.focus([5], action="key")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Target is not the foreground window.", result.stderr)
        self.assertNotIn("Unexpected key dispatch", result.stderr)

    def test_timeout(self):
        result = self.focus([3])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not the foreground", result.stderr)


class DesktopInterruption(unittest.TestCase):
    target = "tool/computer"

    def replay(self, stop_at, reason):
        import io
        from unittest.mock import patch
        import regress
        import test_desktop

        window = {"pid": 42, "hwnd": 7}
        calls = []

        def run(_, action, *args):
            calls.append(action)
            if action == "windows":
                window["title"] = form.call_args.kwargs["env"]["RICHY_TEST_TITLE"]
                return {"windows": [window]}
            if action == "controls":
                if args[1] != "42":
                    raise RuntimeError("Window changed")
                return {"controls": [{"id": k} for k in ("Entry", "Save", "Second", "Result")]}
            if action == stop_at:
                raise RuntimeError(reason)
            return {"focused": True, "sent": "tab"}

        case = test_desktop.Desktop("test_computer_use")
        with (
            patch.object(test_desktop.Desktop, "__unittest_skip__", False, create=True),
            patch.object(sys, "stderr", io.StringIO()),
            patch.object(test_desktop.subprocess, "Popen") as form,
            patch.object(test_desktop, "mcp_windows", return_value=[window]),
            patch.object(test_desktop, "cli", side_effect=run),
        ):
            form.return_value.pid = 42
            form.return_value.poll.return_value = None
            result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=regress.Results).run(case)
            form.return_value.terminate.assert_called_once()
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(calls[-1], stop_at)
        self.assertEqual(calls.count("focus"), 1)
        self.assertEqual(calls.count(stop_at), 1)
        detail = result.cases[case.id()][1]
        self.assertEqual(result.interruptions.get(case.id()), detail.get("step"))
        return detail

    def test_foreground_refusal_after_focus(self):
        reason = "Target is not the foreground window. Inspect windows and focus first."
        for action, step in (("key", "key tab"), ("set_value", "set_value Entry")):
            with self.subTest(action=action):
                case = self.replay(action, reason.replace("Inspect windows", "Inspect\r\nwindows"))
                self.assertEqual(case["status"], "interrupted")
                self.assertEqual(case["step"], step)

    def test_initial_focus_and_unrelated_failures_are_errors(self):
        refusal = "Target is not the foreground window. Inspect windows and focus first."
        for action, reason in (("focus", refusal), ("key", "Window changed. Inspect it again.")):
            with self.subTest(action=action):
                self.assertEqual(self.replay(action, reason)["status"], "error")

    def test_interruption_is_not_a_regression_or_recovery(self):
        import regress

        cases = [{"name": "a", "status": "pass"}, {"name": "b", "status": "interrupted"}]
        report = {"targets": {"tool/computer": {"cases": cases}}}
        change = regress.compare(report, {"a": "interrupted", "b": "pass"})
        self.assertFalse(change["regressed"])
        self.assertFalse(change["recovered"])
