$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class RichyWindow {
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int mode);
}
'@
[void][RichyWindow]::SetProcessDPIAware()
$r = [Console]::In.ReadToEnd() | ConvertFrom-Json
$automation = [System.Windows.Automation.AutomationElement]
function Respond($result) {
    ConvertTo-Json -InputObject $result -Compress -Depth 6
    exit 0
}
if ($r.action -eq 'windows') {
    $front = [RichyWindow]::GetForegroundWindow()
    $windows = @(Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.SessionId -eq [Diagnostics.Process]::GetCurrentProcess().SessionId } |
        ForEach-Object { @{pid=$_.Id; hwnd=$_.MainWindowHandle.ToInt64(); title=$_.MainWindowTitle; active=($_.MainWindowHandle -eq $front)} })
    Respond @{windows=$windows}
}
$handle = [IntPtr]([long]$r.hwnd)
if ($handle -eq [IntPtr]::Zero) {throw 'Choose a window from windows first.'}
$window = $automation::FromHandle($handle)
function Confirm-Window {
    if ($window.Current.ProcessId -ne $r.pid -or $window.Current.NativeWindowHandle -ne $r.hwnd) {
        throw 'Window changed. Inspect it again.'
    }
}
function Confirm-Target {
    Confirm-Window
    if ([RichyWindow]::GetForegroundWindow() -ne $handle) {
        throw 'Target is not the foreground window. Inspect windows and focus first.'
    }
}
Confirm-Window
if ($r.action -eq 'focus') {
    $previous = [RichyWindow]::GetForegroundWindow()
    if ([RichyWindow]::IsIconic($handle)) { [void][RichyWindow]::ShowWindow($handle,9) }
    if ($previous -ne $handle) {
        $tryAutomation = ![RichyWindow]::SetForegroundWindow($handle)
        $timer = [Diagnostics.Stopwatch]::StartNew()
        while ($timer.ElapsedMilliseconds -lt 1500) {
            $front = [RichyWindow]::GetForegroundWindow()
            if ($front -eq $handle) { break }
            # Never compete with a different window that took focus during the request.
            if ($front -ne [IntPtr]::Zero -and $front -ne $previous) { break }
            if ($tryAutomation -and $timer.ElapsedMilliseconds -ge 200 -and $front -eq $previous) {
                Confirm-Window
                # Try the same UI Automation element once. Only the foreground check proves success.
                try { $window.SetFocus() } catch [System.InvalidOperationException] { break }
                $tryAutomation = $false
            }
            Start-Sleep -Milliseconds 40
        }
    }
    # A short-lived activation can disappear while the window is still opening.
    Confirm-Target
    Start-Sleep -Milliseconds 120
    Confirm-Target
    Respond @{focused=$true}
}
if ($r.action -eq 'screenshot') {
    Confirm-Target
    $b = $window.Current.BoundingRectangle
    $rect = [Drawing.Rectangle]::Intersect([Windows.Forms.SystemInformation]::VirtualScreen, [Drawing.Rectangle]::new($b.X,$b.Y,$b.Width,$b.Height))
    if ($rect.Width -lt 1 -or $rect.Height -lt 1 -or $rect.Width*$rect.Height -gt 16000000) {throw 'Cannot capture this window size.'}
    $image = [Drawing.Bitmap]::new($rect.Width,$rect.Height)
    $g = [Drawing.Graphics]::FromImage($image)
    $stream = [IO.MemoryStream]::new()
    try {
        Confirm-Target
        $g.CopyFromScreen($rect.Location,[Drawing.Point]::Empty,$rect.Size)
        Confirm-Target
        $image.Save($stream,[Drawing.Imaging.ImageFormat]::Png)
        $png = [Convert]::ToBase64String($stream.ToArray())
    } finally { $g.Dispose(); $image.Dispose(); $stream.Dispose() }
    Respond @{png=$png; width=$rect.Width; height=$rect.Height}
}
if ($r.action -eq 'key') {
    Confirm-Target
    $keymap = @{tab='{TAB}'; backtab='+{TAB}'; enter='{ENTER}'; escape='{ESC}'; space=' '; up='{UP}'; down='{DOWN}'; left='{LEFT}'; right='{RIGHT}'; f6='{F6}'}
    if (!$keymap.ContainsKey($r.key)) {throw 'Unsupported key.'}
    [Windows.Forms.SendKeys]::SendWait($keymap[$r.key])
    Respond @{sent=$r.key}
}
$tree = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)
$items = @()
$found = @()
foreach ($control in $tree) {
    $info = $control.Current
    if ($info.IsPassword) {continue}
    if ($r.action -eq 'controls') {
        if ($items.Count -ge 250) {break}
        $items += @{id=$info.AutomationId; name=$info.Name; type=$info.ControlType.ProgrammaticName; enabled=$info.IsEnabled; offscreen=$info.IsOffscreen; focused=$info.HasKeyboardFocus; access=$info.AccessKey}
    } elseif (($r.id -or $r.name) -and (!$r.id -or $info.AutomationId -ceq $r.id) -and (!$r.name -or $info.Name -ceq $r.name)) {
        $found += $control
    }
}
if ($r.action -eq 'controls') { Respond @{controls=$items; truncated=($tree.Count -gt 250)} }
if ($found.Count -ne 1) {throw 'Expected one non-password control. Inspect controls again.'}
$target = $found[0]
Confirm-Target
if (!$target.Current.IsEnabled -or $target.Current.IsOffscreen -or $target.Current.IsPassword) {throw 'Unavailable control.'}
switch ($r.action) {
    'invoke' { $target.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
    'set_value' { $target.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue([string]$r.text) }
    'value' { Respond @{value=$target.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value} }
    'select' { $target.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern).Select() }
    'focus_control' { $target.SetFocus() }
    default {throw 'Unsupported action.'}
}
Respond @{completed=$r.action}
