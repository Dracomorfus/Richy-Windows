$ErrorActionPreference = 'Stop'
$cfg = [Console]::In.ReadToEnd() | ConvertFrom-Json
$mutex = [Threading.Mutex]::new($false, "Local\$($cfg.identity)")
if (!$mutex.WaitOne(0)) { exit }
Add-Type -AssemblyName PresentationFramework, System.Windows.Forms, System.Drawing
Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $cfg.root '_tools\Launcher.cs'))) -ReferencedAssemblies System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $cfg.root '_tools\Monogram.cs'))) -ReferencedAssemblies System.Drawing
$app = [Windows.Application]::new()
$app.ShutdownMode = 'OnExplicitShutdown'
[xml]$markup = [IO.File]::ReadAllText((Join-Path $cfg.root '_tools\Launcher.xaml'))
$win = [Windows.Markup.XamlReader]::Load([Xml.XmlNodeReader]::new($markup))
$win.Title = $cfg.name
$win.FindName('DisplayName').Text = $cfg.name
$win.FindName('Monogram').Text = $cfg.initial
if ([Windows.SystemParameters]::HighContrast) {
    foreach ($k in 'Ink','Muted','Line','Accent') { $win.Resources[$k] = [Windows.SystemColors]::WindowTextBrush }
    foreach ($k in 'Paper','Soft') { $win.Resources[$k] = [Windows.SystemColors]::WindowBrush }
}
$ui = @{}
foreach ($name in 'CloseMenu','NewChat','DropChat','Choose','Workspace','Commands','Models','Current','NewKey','DropKey','Tip','Feedback','Provider','Model','Back','SaveModel','Format') {
    $ui[$name] = $win.FindName($name)
}
$clientNames = [ordered]@{codex='Codex';claude='Claude Code';opencode='OpenCode';grok='Grok via OpenCode'}
foreach ($v in $clientNames.Values) { [void]$ui.Provider.Items.Add($v) }
$recent = @{}
$recentFile = Join-Path (Split-Path $cfg.status) 'models.json'
if (Test-Path -LiteralPath $recentFile) {
    $seen = [IO.File]::ReadAllText($recentFile) | ConvertFrom-Json
    foreach ($k in $clientNames.Keys) { if ($seen.$k) { $recent[$k] = @($seen.$k) } }
}
$script:active = $cfg.prefs
$script:closing = $false
$script:previous = [IntPtr]::Zero
$script:pending = $false
$script:errors = @()
$ui.NewKey.Text = $cfg.keys.new.label
$ui.DropKey.Text = $cfg.keys.dropdown.label.Replace('Backtick',[string][char]96)
function Feedback([string]$message) {
    $ui.Feedback.Text = $message
    $ui.Feedback.Visibility = if ($message) { 'Visible' } else { 'Collapsed' }
}
function Read-Selection {
    if (Test-Path -LiteralPath $cfg.settings) {
        $s = [IO.File]::ReadAllText($cfg.settings) | ConvertFrom-Json
        $provider = if ($s.provider) { $s.provider } else { 'codex' }
        $model = if ($s.model) { $s.model } else { 'default' }
        $script:active = @{provider=$provider;model=$model}
    }
    $ui.Current.Text = "$($clientNames[$active.provider])  /  $($active.model)"
    $ui.Current.ToolTip = $ui.Current.Text
}
function Load-Models {
    if ($ui.Provider.SelectedIndex -lt 0) { return }
    $p = @($clientNames.Keys)[$ui.Provider.SelectedIndex]
    $ui.Model.Items.Clear()
    if ($p -ne 'grok') { [void]$ui.Model.Items.Add('default') }
    $choices = @($recent[$p])
    if ($p -eq 'codex') { $choices += @($cfg.codex) }
    if ($p -eq 'claude') { $choices += @('sonnet','opus','haiku') }
    if ($p -eq $active.provider) { $choices = @($active.model) + $choices }
    foreach ($item in $choices) {
        if ($item -and !$ui.Model.Items.Contains($item)) { [void]$ui.Model.Items.Add($item) }
    }
    $ui.Model.Text = if ($p -eq $active.provider) { $active.model } elseif ($p -eq 'grok') { '' } else { 'default' }
    $ui.Format.Text = switch ($p) {
        'grok' { 'Enter an xai/grok-... model ID listed by OpenCode.' }
        'opencode' { 'Use default or type a provider/model ID.' }
        default { 'Select a recent model or type an ID. Default follows the client.' }
    }
}
function Position-Menu {
    $screen = [Windows.Forms.Screen]::FromPoint([Windows.Forms.Cursor]::Position).WorkingArea
    $win.UpdateLayout()
    $scale = [Windows.Media.VisualTreeHelper]::GetDpi($win).DpiScaleX
    $win.Left = ($screen.Left + [Math]::Max(0,($screen.Width-$win.ActualWidth*$scale)/2)) / $scale
    $win.Top = ($screen.Top + [Math]::Max(0,($screen.Height-$win.ActualHeight*$scale)*0.34)) / $scale
}
function Hide-Menu([bool]$restore=$true) {
    $win.Hide()
    if ($restore -and $previous -ne [IntPtr]::Zero) { [void][RichyKeys]::SetForegroundWindow($previous) }
}
function Display-Menu([bool]$models=$false) {
    if (!$win.IsVisible) { $script:previous = [RichyKeys]::GetForegroundWindow() }
    Read-Selection
    Feedback ''
    if ($models) {
        $ui.Commands.Visibility='Collapsed'
        $ui.Models.Visibility='Visible'
        $ui.Provider.SelectedIndex = [array]::IndexOf(@($clientNames.Keys),$active.provider)
        Load-Models
        $focus = $ui.Provider
    } else {
        $ui.Models.Visibility='Collapsed'
        $ui.Commands.Visibility='Visible'
        $focus = $ui.NewChat
        if ($errors.Count) { Feedback ("Already assigned in Windows: "+($errors -join ', ')+". Use launcher configure.") }
    }
    $win.Show()
    Position-Menu
    [void]$win.Activate()
    [void]$focus.Focus()
}
function Save-Selection {
    $p = @($clientNames.Keys)[$ui.Provider.SelectedIndex]
    $value = $ui.Model.Text.Trim()
    if ($value -and $value -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,127}$') {
        Feedback 'Use a model ID without spaces or flags.'
        return
    }
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName=$cfg.python
    $info.Arguments='-X utf8 "_tools\launcher.py" select'
    $info.WorkingDirectory=$cfg.root
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    $info.RedirectStandardInput=$true
    $info.RedirectStandardError=$true
    $info.RedirectStandardOutput=$true
    $process = [Diagnostics.Process]::Start($info)
    try {
        $process.StandardInput.WriteLine((@{provider=$p;model=$value} | ConvertTo-Json -Compress))
        $process.StandardInput.Close()
        if (!$process.WaitForExit(5000)) { Feedback 'Save is taking longer than expected. Reopen the menu to check.'; return }
        if ($process.ExitCode) { Feedback ($process.StandardError.ReadToEnd().Trim()); return }
        $saved = $process.StandardOutput.ReadToEnd() | ConvertFrom-Json
    } finally { $process.Dispose() }
    if ($saved.model -ne 'default') {
        $recent[$p] = @(@($saved.model) + @($recent[$p]) | Where-Object { $_ } | Select-Object -Unique -First 8)
        [IO.File]::WriteAllText($recentFile,($recent | ConvertTo-Json -Compress))
    }
    Display-Menu
    Feedback 'Saved for new chats. Running chats keep their model.'
}
function Launch-Chat($entry) {
    Hide-Menu $false
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.FileName=$entry.file
    $info.Arguments=$entry.args
    $info.WorkingDirectory=$cfg.root
    $info.UseShellExecute=$false
    [void][Diagnostics.Process]::Start($info)
}
$timer=[Windows.Threading.DispatcherTimer]::new()
$timer.Interval=[TimeSpan]::FromMilliseconds(65)
# The tray can restart while the terminal and its unsent input remain open.
$dropFile = Join-Path (Split-Path $cfg.status) 'dropdown.json'
$script:dropWindow = $null
if ([IO.File]::Exists($dropFile)) {
    try {
        $saved = [IO.File]::ReadAllText($dropFile) | ConvertFrom-Json
        $script:dropWindow = @{handle=[IntPtr]([long]$saved.handle);owner=[string]$saved.owner}
    } catch { $script:dropWindow = $null }
}
function Find-Dropdown {
    if ($dropWindow) {
        $owner = [RichyKeys]::TerminalOwner($dropWindow.handle)
        if ($owner -and $owner -ceq $dropWindow.owner) { return $dropWindow.handle }
        $script:dropWindow = $null
        try { [IO.File]::Delete($dropFile) } catch {}
    }
    $handle = [RichyKeys]::Terminal($cfg.dropdown.title)
    if ($handle -ne [IntPtr]::Zero) {
        $owner = [RichyKeys]::TerminalOwner($handle)
        if ($owner) {
            $script:dropWindow = @{handle=$handle;owner=$owner}
            $record = @{handle=$handle.ToInt64();owner=$owner} | ConvertTo-Json -Compress
            # A failed cache write must not lose the live window.
            try { [IO.File]::WriteAllText($dropFile,$record) } catch {}
        }
    }
    return $handle
}
function Show-Chat([IntPtr]$handle) {
    $screen=[Windows.Forms.Screen]::FromPoint([Windows.Forms.Cursor]::Position).WorkingArea
    $w = [int]($screen.Width * 0.92)
    $h = [int]($screen.Height * 0.58)
    $x = $screen.Left + [int](($screen.Width - $w)/2)
    if ([RichyKeys]::IsIconic($handle)) { [void][RichyKeys]::ShowWindowAsync($handle,9) }
    [void][RichyKeys]::SetWindowPos($handle,[IntPtr]::Zero,$x,$screen.Top,$w,$h,0x0040)
    [void][RichyKeys]::SetForegroundWindow($handle)
}
$timer.Add_Tick({
    $found = Find-Dropdown
    if ($found -ne [IntPtr]::Zero -or [DateTime]::UtcNow -gt $script:deadline) {
        $timer.Stop()
        $script:pending=$false
        if ($found -ne [IntPtr]::Zero) { Show-Chat $found }
        else { Display-Menu; Feedback 'Could not locate the drop-down. Check Windows Terminal and the selected client.' }
    }
})
function Toggle-Chat {
    if ($pending) { return }
    $h = Find-Dropdown
    if ($h -eq [IntPtr]::Zero) {
        Launch-Chat $cfg.dropdown
        $script:pending=$true
        $script:deadline=[DateTime]::UtcNow.AddSeconds(12)
        $timer.Start()
    } elseif ($h -eq [RichyKeys]::GetForegroundWindow() -and ![RichyKeys]::IsIconic($h)) {
        [void][RichyKeys]::ShowWindowAsync($h,6)
    } else {
        Hide-Menu $false
        Show-Chat $h
    }
}
function Action([int]$id) {
    try {
        switch ($id) {
            1 { if ($win.IsVisible) { Hide-Menu } else { Display-Menu } }
            2 { Launch-Chat $cfg.new }
            3 { Toggle-Chat }
            4 { Display-Menu $true }
            5 { $script:closing=$true; $app.Shutdown() }
        }
    } catch { Display-Menu; Feedback $_.Exception.Message }
}
$win.Add_Closing({ param($sender,$e)
    if (!$script:closing) { $e.Cancel=$true; Hide-Menu }
})
$win.Add_PreviewKeyDown({ param($sender,$e)
    if ($e.Key -eq 'Escape') {
        if ($ui.Model.IsDropDownOpen -or $ui.Provider.IsDropDownOpen) { return }
        $e.Handled=$true
        if ($ui.Models.IsVisible) { Display-Menu } else { Hide-Menu }
    } elseif ($e.Key -eq 'M' -and [Windows.Input.Keyboard]::Modifiers -eq 'Control') {
        $e.Handled=$true; Display-Menu $true
    } elseif ($ui.Commands.IsVisible -and $e.Key -in 'Up','Down') {
        $e.Handled=$true
        $buttons=@($ui.NewChat,$ui.DropChat,$ui.Choose,$ui.Workspace)
        $ix=[array]::IndexOf($buttons,[Windows.Input.Keyboard]::FocusedElement)
        $delta=if ($e.Key -eq 'Down') {1} else {3}
        [void]$buttons[($ix+$delta)%4].Focus()
    }
})
$ui.CloseMenu.Add_Click({ Hide-Menu })
$ui.NewChat.Add_Click({ Action 2 })
$ui.DropChat.Add_Click({ Action 3 })
$ui.Choose.Add_Click({ Action 4 })
$ui.Workspace.Add_Click({ Hide-Menu $false; Start-Process -FilePath explorer.exe -ArgumentList ('"'+$cfg.workspace+'"') })
$ui.Back.Add_Click({ Display-Menu })
$ui.Provider.Add_SelectionChanged({ Load-Models })
$ui.SaveModel.Add_Click({ try { Save-Selection } catch { Feedback $_.Exception.Message } })
$tray=[Windows.Forms.NotifyIcon]::new()
$context=[Windows.Forms.ContextMenuStrip]::new()
$tray.Text=$cfg.name
$icon = [RichyMonogram]::Create($cfg.initial)
[RichyMonogram]::Write($icon,$cfg.icon)
$tray.Icon = $icon
$win.Icon = [Windows.Interop.Imaging]::CreateBitmapSourceFromHIcon($icon.Handle,[Windows.Int32Rect]::Empty,[Windows.Media.Imaging.BitmapSizeOptions]::FromEmptyOptions())
$tray.ContextMenuStrip=$context
[void]$context.Items.Add("$($cfg.name) menu",$null,[EventHandler]{ Display-Menu })
[void]$context.Items.Add('New chat',$null,[EventHandler]{ Action 2 })
[void]$context.Items.Add('Drop-down chat',$null,[EventHandler]{ Action 3 })
[void]$context.Items.Add("Manage $($cfg.name)",$null,[EventHandler]{
    Start-Process -FilePath $cfg.python -WorkingDirectory $cfg.root -ArgumentList '-X utf8 richy.py manage' -WindowStyle Hidden
})
[void]$context.Items.Add('Choose model',$null,[EventHandler]{ Action 4 })
[void]$context.Items.Add([Windows.Forms.ToolStripSeparator]::new())
[void]$context.Items.Add("Quit $($cfg.name) tray",$null,[EventHandler]{ Action 5 })
$tray.Add_MouseClick({param($sender,$e) if ($e.Button -eq 'Left') { Action 1 }})
$receiver=[RichyKeys]::new($cfg.identity,$cfg.message)
try {
    $receiver.Dispatch=[Action[int]]{param($id) Action $id}
    foreach ($key in $cfg.keys.PSObject.Properties.Value) {
        if (!$receiver.Bind($key.id,$key.mods,$key.key)) { $script:errors += $key.label }
    }
    $ui.Tip.Text = "$($cfg.keys.menu.label)   /   Quick menu"
    $tray.Visible=$true
    [IO.File]::WriteAllText($cfg.status,(@{pid=$PID;conflicts=$errors} | ConvertTo-Json -Compress))
    if ($errors.Count) { $tray.ShowBalloonTip(5000,$cfg.name,'Shortcut in use. Open the tray menu for details.','Warning') }
    if ($cfg.initialAction) { Action $cfg.initialAction }
    [void]$app.Run()
} finally {
    $timer.Stop()
    $receiver.Dispose()
    $tray.Visible=$false
    $tray.Dispose()
    $icon.Dispose()
    $context.Dispose()
    [IO.File]::Delete($cfg.status)
    $mutex.ReleaseMutex()
    $mutex.Dispose()
}
