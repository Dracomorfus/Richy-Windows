$ErrorActionPreference = 'Stop'
. ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $PWD '_tools\Prerequisites.ps1'))))
Update-RichyPath
Add-Type -AssemblyName PresentationFramework,System.Windows.Forms
$script:root = $PWD.Path
Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $root '_tools\Monogram.cs'))) -ReferencedAssemblies System.Drawing
[xml]$xml = [IO.File]::ReadAllText((Join-Path $root '_tools\Manager.xaml'))
$win = [Windows.Markup.XamlReader]::Load([Xml.XmlNodeReader]::new($xml))
$win.Height = [Math]::Min($win.Height, [Windows.SystemParameters]::WorkArea.Height)
if ([Windows.SystemParameters]::HighContrast) {
    foreach ($k in 'Ink','Muted','Line','Accent','Warning') { $win.Resources[$k] = [Windows.SystemColors]::WindowTextBrush }
    foreach ($k in 'Paper','Soft') { $win.Resources[$k] = [Windows.SystemColors]::WindowBrush }
}
$ui = @{}
foreach ($node in $xml.SelectNodes('//*[@Name]')) {
    $name = $node.GetAttribute('Name')
    $ui[$name] = $win.FindName($name)
}
$clients = [ordered]@{codex='Codex';claude='Claude Code';opencode='OpenCode';grok='Grok via OpenCode'}
foreach ($value in $clients.Values) { [void]$ui.Provider.Items.Add($value) }
$script:prefs = $null
$script:task = $null
$services = [ordered]@{github='GitHub';langfuse='Langfuse';vm='Windows VM'}
$checks = @{}
$script:checkAgain = $false
$script:summary = 'Checking services...'
$destination = Join-Path $env:LOCALAPPDATA 'Programs\Richy-Windows'
$timer = [Windows.Threading.DispatcherTimer]::new()
$timer.Interval = [TimeSpan]::FromMilliseconds(180)

function Feedback([string]$message, [bool]$failed=$false) {
    $brush = if ($failed) { 'Warning' } else { 'Muted' }
    $ui.Status.Foreground = $win.Resources[$brush]
    $ui.Status.Text = $message
}
function Page($name, $title, $intro) {
    $height = switch ($name) { 'Form' { 718 } 'Dashboard' { 636 } default { 400 } }
    $win.Height = [Math]::Min($height, [Windows.SystemParameters]::WorkArea.Height)
    foreach ($part in 'Welcome','Form','Dashboard') {
        $ui[$part].Visibility = if ($name -eq $part) { 'Visible' } else { 'Collapsed' }
    }
    $ui.Refresh.Visibility = $ui.Dashboard.Visibility
    $ui.Naming.Visibility = if ($name -in 'Form','Naming') { 'Visible' } else { 'Collapsed' }
    $ui.NameActions.Visibility = if ($name -eq 'Naming') { 'Visible' } else { 'Collapsed' }
    $ui.ResetName.Visibility = if ($name -eq 'Naming' -and $prefs.ask_name) { 'Collapsed' } else { 'Visible' }
    $ui.Heading.Text = $title
    $ui.Intro.Text = $intro
}
function Display-Identity([string]$label, [string]$initial) {
    $label = $label.Trim()
    if (!$label) { $label = 'Richy' }
    if (!$initial) { $initial = [Globalization.StringInfo]::GetNextTextElement($label).ToUpperInvariant() }
    $win.Title = "$label for Windows"
    if ($ui.Form.IsVisible -and !$prefs.ready) { $ui.Heading.Text = "Set up $label" }
    if ($ui.Monogram.Text -cne $initial -or !$win.Icon) {
        $ui.Monogram.Text = $initial
        $icon = [RichyMonogram]::Create($initial)
        try {
            $win.Icon = [Windows.Interop.Imaging]::CreateBitmapSourceFromHIcon($icon.Handle,[Windows.Int32Rect]::Empty,[Windows.Media.Imaging.BitmapSizeOptions]::FromEmptyOptions())
        } finally { $icon.Dispose() }
    }
}
function Edit-Name {
    $ui.DisplayName.Text = $prefs.name
    $ui.CancelName.Content = if ($prefs.ask_name) { 'Keep Richy' } else { 'Cancel' }
    Page Naming 'Choose a name' 'Your tools, shortcuts and workspace stay the same.'
    Feedback 'Choose a name you are comfortable sharing with your AI client. You can change it here later.'
    $ui.DisplayName.SelectAll()
    [void]$ui.DisplayName.Focus()
}
function Edit-Setup {
    $ui.DisplayName.Text = $prefs.name
    $ui.Folder.Text = $prefs.folder
    $ui.Provider.SelectedItem = $clients[$prefs.provider]
    $ui.Model.Text = $prefs.model
    $ui.Install.IsChecked = !$prefs.ready
    $ui.ClientIdentity.Visibility = if ($prefs.provider -eq 'codex') { 'Visible' } else { 'Collapsed' }
    if ($prefs.ready) {
        Page Form 'Edit setup' 'Changes apply to future sessions.'
        Feedback 'Restart the tray after changing the data folder.'
    } else {
        Page Form 'Set up Richy' 'Choose where your work lives and how you want to chat.'
        Feedback 'Backups, sync, automatic updates and the Windows VM are optional and stay off by default.'
    }
}
function Show-Profile {
    $script:label = if ($prefs.name) { $prefs.name } else { 'Richy' }
    Display-Identity $label $prefs.initial
    $ui.Launch.Content = "Start $label"
    $ui.NameQuestion.Text = if ($label -ceq 'Richy') { "Would you like to change Richy's name?" } else { 'Assistant name' }
    if (!$prefs.ready) { Edit-Setup; return }
    if ($prefs.ask_name) { Edit-Name; return }
    Page Dashboard "Manage $label" $script:summary
    $model = if ($prefs.model) { $prefs.model } else { 'Client default' }
    $ui.Selected.Text = $clients[$prefs.provider] + '   /   ' + $model
    $ui.Account.Text = 'GitHub   /   Saved account @' + $prefs.github
    $ui.Location.Text = $prefs.folder
    foreach ($key in 'menu','new','dropdown') {
        $field = if ($key -eq 'dropdown') { 'DropKey' } else { $key + 'Key' }
        $ui[$field].Text = ([string]$prefs.shortcuts.$key).Replace('Backtick',('Backtick (' + [char]96 + ')'))
    }
    Feedback 'Select a status for details. Check setup verifies GitHub and your data folder.'
}
function Request {
    return @{name=$ui.DisplayName.Text;folder=$ui.Folder.Text;provider=@($clients.Keys)[$ui.Provider.SelectedIndex];model=$ui.Model.Text;install=[bool]$ui.Install.IsChecked}
}

# Fixed command lines only. Folder and model values travel as UTF-8 JSON on stdin.
function New-ManagerJob($kind, $line, [bool]$interactive=$false, $payload=$null) {
    $info = [Diagnostics.ProcessStartInfo]::new()
    $info.WorkingDirectory = $script:root
    $info.FileName = $env:ComSpec
    $info.Arguments = '/d /c ' + $line
    $info.UseShellExecute = $interactive
    if (!$interactive) {
        $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $info.RedirectStandardInput = $true
    }
    $proc = [Diagnostics.Process]::Start($info)
    $job = @{kind=$kind;process=$proc}
    if (!$interactive) {
        $job.output = $proc.StandardOutput.ReadToEndAsync()
        $job.errors = $proc.StandardError.ReadToEndAsync()
        if ($payload) {
            $bytes = [Text.Encoding]::UTF8.GetBytes(($payload | ConvertTo-Json -Compress))
            $proc.StandardInput.BaseStream.Write($bytes,0,$bytes.Length)
        }
        $proc.StandardInput.Close()
    }
    return $job
}
function Run-Task($kind, $line, $message, [bool]$interactive=$false, $payload=$null) {
    if ($script:task) { return }
    try {
        $script:task = New-ManagerJob $kind $line $interactive $payload
        $ui.Body.IsEnabled = $false
        $ui.Refresh.IsEnabled = $false
        $ui.Progress.Visibility = 'Visible'
        Feedback $message
        $timer.Start()
    } catch { Feedback $_.Exception.Message $true }
}

# Read-only checks may finish in any order. They never lock the form or prevent closing.
function Set-Indicator($key, $text='Unverified', $detail='Refresh status to try again.', $tone='warning', $account=$null) {
    $brush = switch ($tone) { 'good' { 'Accent' } 'warning' { 'Warning' } default { 'Muted' } }
    $who = if ($account) { $account } else { $text }
    if ($key -eq 'codex') {
        $ui.CodexUser.Text = $who
        $ui.ClientIdentity.Text = $ui.CodexAccount.Text = "Codex CLI   /   $who"
        $ui.CodexDetail.Text = $detail
        return
    }
    if ($key -eq 'github') {
        if ($text -eq 'Mismatch') { $who += "   (saved @$($prefs.github))" }
        $ui.GitHubUser.Text = $who
        $ui.Identity.Text = "GitHub CLI   /   $who"
        if ($account) { $detail = "Active account $account. $detail" }
    }
    $ui[$key+'Status'].Text = $text
    $ui[$key+'Status'].Foreground = $win.Resources[$brush]
    $ui[$key+'Detail'].Text = $detail
    $card = $ui[$key+'Card']
    $card.ToolTip = $detail
    [Windows.Automation.AutomationProperties]::SetName($card, "$($services[$key]) $text. Show connections")
}
function Refresh-Status {
    if ($checks.Count) { $script:checkAgain = $true; return }
    $ui.Refresh.IsEnabled = $false
    $script:summary = 'Checking services...'
    if ($ui.Dashboard.IsVisible) { $ui.Intro.Text = $script:summary }
    $keys = if ($ui.Dashboard.IsVisible) { @($services.Keys) + 'codex' } else { 'github','codex' }
    foreach ($key in $keys) {
        Set-Indicator $key 'Checking...' 'Waiting for a result.' 'neutral'
        $line = "Richy.cmd manage --status $key"
        if ($key -in 'github','codex') { $line += ' --show-account' }
        try { $checks[$key] = New-ManagerJob $key $line }
        catch { Set-Indicator $key }
    }
    if ($checks.Count) { $timer.Start() } else { Update-Checks }
}
function Update-Checks {
    foreach ($key in @($checks.Keys)) {
        $job = $checks[$key]
        if (!$job.process.HasExited) { continue }
        try {
            $result = $job.output.Result | ConvertFrom-Json
            if ($job.process.ExitCode -ne 0 -or !$result.label -or !$result.detail) { throw 'Missing result' }
            Set-Indicator $key $result.label $result.detail $result.tone $result.account
        } catch { Set-Indicator $key } finally {
            $job.process.Dispose()
            $checks.Remove($key)
        }
    }
    if (!$checks.Count) {
        if ($script:checkAgain) { $script:checkAgain = $false; Refresh-Status; return }
        $script:summary = 'Last checked at ' + (Get-Date -Format T)
        if ($ui.Dashboard.IsVisible) { $ui.Intro.Text = $script:summary }
        $ui.Refresh.IsEnabled = !$script:task
    }
}
function Inspect-PC {
    Page Welcome 'Set up Richy' 'Check the tools on this PC before choosing a workspace.'
    $ui.Prepare.Content = 'Install tools'
    $ui.Requirements.Text = 'Richy needs Git, GitHub CLI and Python 3.12 or newer. WinGet will also install missing Node.js and FFmpeg packages.'
    if (!(Test-RichyTool 'python') -or !(Test-RichyTool 'git.exe') -or !(Test-RichyTool 'gh.exe')) {
        Feedback 'Review the WinGet prompts in the installation window.'
    } elseif (!(Test-Path -LiteralPath (Join-Path $root '.git'))) {
        $ui.Prepare.Content = 'Download and continue'
        $ui.Requirements.Text = "This is an extracted download. Install a fresh copy of Dracomorfus/Richy-Windows from GitHub in $destination to enable updates and per-project settings."
        Feedback 'Existing folders will be left untouched.'
    } else {
        Run-Task state 'Richy.cmd manage --state' 'Reading local settings...'
    }
}
function Save-Profile {
    Run-Task apply 'Richy.cmd manage --apply' 'Checking GitHub and preparing your workspace. Installation can take several minutes.' $false (Request)
}
function Finish-Task($job) {
    $proc = $job.process
    if ($job.kind -in 'tray','startup') {
        $line = ($job.output.Result.Trim() -split '\n')[-1]
        $data = if ($line.StartsWith('{')) { $line | ConvertFrom-Json }
        if ($data.error) { throw $data.error }
        if ($proc.ExitCode -ne 0 -or $data.registered -isnot [bool] -or !$data.registered) {
            throw 'Could not verify shortcut registration. Run Richy.cmd launcher status and retry.'
        }
    }
    if ($job.kind -in 'state','verify','apply','rename') {
        $line = ($job.output.Result.Trim() -split '\n')[-1]
        if (!$line -or !$line.StartsWith('{')) {
            throw 'Check Python 3.12+, Git and your checkout with Setup.cmd --plan.'
        }
        $data = $line | ConvertFrom-Json
        if ($data.error) { throw $data.error }
        if ($proc.ExitCode -ne 0 -or !$data.folder) { throw 'Could not confirm settings. Run Richy.cmd setup --check.' }
        $script:prefs = $data
        Show-Profile
        if ($ui.Dashboard.IsVisible -or $ui.Form.IsVisible) { Refresh-Status }
        if ($data.message) { Feedback $data.message }
        return
    }
    if ($proc.ExitCode -ne 0) {
        switch ($job.kind) {
            'github' { throw 'Sign-in did not finish. Try again or run gh auth login in a terminal.' }
            'login' { throw 'Client sign-in did not finish. Check your client installation and try again.' }
            'clone' { throw 'Download failed. Check network access and the target folder, then try a fresh Git clone.' }
            'tools' { throw 'Review the WinGet result and retry. Run Setup.cmd --plan to list any missing tools.' }
            'deps' { throw 'Review the WinGet result and retry. Run Setup.cmd --plan to list any missing tools.' }
            default { throw 'Tray action failed. Check Windows Terminal and run Richy.cmd launcher status.' }
        }
    }
    switch ($job.kind) {
        'tools' { Update-RichyPath; Inspect-PC }
        'deps' { Update-RichyPath; Save-Profile }
        'clone' {
            Start-Process -FilePath $env:ComSpec -WorkingDirectory $destination -ArgumentList '/d /c Setup.cmd'
            $win.Close()
        }
        'github' {
            if ($ui.Dashboard.IsVisible) { Feedback 'GitHub sign-in finished.' }
            else { Feedback 'GitHub sign-in finished. Save to verify the account.' }
        }
        'login' { Feedback "Client sign-in finished. Start $label when ready." }
        'tray' { Feedback "Shortcuts registered. Look for the $($prefs.initial) icon in the notification area." }
        'startup' { Feedback "Shortcuts registered. Added $label to Start and enabled the tray at sign-in." }
        'remove' { Feedback 'Stopped this tray and removed its shortcuts. Your data and open chats are unchanged.' }
    }
}
$timer.Add_Tick({
    if ($checks.Count) { Update-Checks }
    $job = $script:task
    if ($job -and $job.process.HasExited) {
        $script:task = $null
        $ui.Body.IsEnabled = $true
        $ui.Refresh.IsEnabled = !$checks.Count
        $ui.Progress.Visibility = 'Hidden'
        try { Finish-Task $job } catch {
            Feedback $_.Exception.Message $true
            if ($job.kind -eq 'verify') { Refresh-Status }
        } finally { $job.process.Dispose() }
        if ($job.kind -in 'github','login') { Refresh-Status }
    }
    if (!$script:task -and !$checks.Count) { $timer.Stop() }
})
$ui.Prepare.Add_Click({
    if ($ui.Prepare.Content -eq 'Download and continue') {
        if (Test-Path -LiteralPath $destination) {
            Feedback "Folder already exists. Open Setup.cmd in $destination if you trust that installation, or choose a fresh Git clone elsewhere." $true
            return
        }
        # The path travels via the working directory, never through cmd interpolation.
        try {
            $parent = [IO.Directory]::CreateDirectory((Split-Path $destination)).FullName
            $script:root = $parent
            Run-Task clone 'git.exe clone https://github.com/Dracomorfus/Richy-Windows.git Richy-Windows' 'Downloading Richy from GitHub...'
        } catch { Feedback $_.Exception.Message $true } finally { $script:root = $PWD.Path }
    } else { Run-Task tools 'Setup.cmd --tools' 'Review installation in the WinGet window.' $true }
})
$ui.Provider.Add_SelectionChanged({
    $ui.Model.Text = ''
    $ui.ClientIdentity.Visibility = if ($ui.Provider.SelectedIndex -eq 0) { 'Visible' } else { 'Collapsed' }
    $ui.Format.Text = switch ($ui.Provider.SelectedIndex) {
        3 { 'Required for Grok. Enter the exact xai/grok-... ID from OpenCode.' }
        2 { 'Enter provider/model or leave blank for the client default.' }
        default { 'Leave blank to use the client default.' }
    }
})
$ui.Browse.Add_Click({
    $dialog = [Windows.Forms.FolderBrowserDialog]::new()
    $dialog.Description = "Choose a dedicated folder for your private $label data"
    $dialog.SelectedPath = $ui.Folder.Text
    try { if ($dialog.ShowDialog() -eq 'OK') { $ui.Folder.Text = $dialog.SelectedPath } }
    finally { $dialog.Dispose() }
})
$githubLogin = { Run-Task github 'gh.exe auth login --hostname github.com --web' 'Complete sign-in with GitHub in the other window.' $true }
$ui.GitHub.Add_Click($githubLogin)
$ui.SignIn.Add_Click($githubLogin)
$ui.Refresh.Add_Click({ Refresh-Status })
foreach ($key in $services.Keys) {
    $ui[$key+'Card'].Add_Click({ $ui.Connections.IsSelected = $true; [void]$ui.Connections.Focus() })
}
$ui.Save.Add_Click({
    if ($ui.Install.IsChecked -and (!(Get-Command npm.cmd -ErrorAction SilentlyContinue) -or !(Get-Command ffmpeg.exe -ErrorAction SilentlyContinue))) {
        Run-Task deps 'Setup.cmd --tools' 'Review missing tools in the WinGet window.' $true
    } else { Save-Profile }
})
$ui.Cancel.Add_Click({ if ($prefs.ready) { Show-Profile } else { $win.Close() } })
$ui.DisplayName.Add_TextChanged({ Display-Identity $ui.DisplayName.Text '' })
$ui.ResetName.Add_Click({ $ui.DisplayName.Text = 'Richy'; $ui.DisplayName.SelectAll(); [void]$ui.DisplayName.Focus() })
$ui.Rename.Add_Click({ Edit-Name })
$ui.CancelName.Add_Click({
    if ($prefs.ask_name) { Run-Task rename 'Richy.cmd manage --rename' 'Keeping Richy...' $false @{name='Richy'} }
    else { Show-Profile }
})
$ui.SaveName.Add_Click({ Run-Task rename 'Richy.cmd manage --rename' 'Saving the name...' $false @{name=$ui.DisplayName.Text} })
$ui.Edit.Add_Click({ Edit-Setup })
$ui.Verify.Add_Click({ Run-Task verify 'Richy.cmd manage --verify' 'Checking GitHub and the data folder...' })
$ui.Login.Add_Click({ Run-Task login 'Richy.cmd integrations --login' 'Finish client sign-in in the other window.' $true })
$ui.Launch.Add_Click({
    try { Start-Process -FilePath $env:ComSpec -ArgumentList '/d /k Richy.cmd start' -WorkingDirectory $root }
    catch { Feedback $_.Exception.Message $true }
})
$ui.Tray.Add_Click({ Update-RichyPath; Run-Task tray 'Richy.cmd manage --tray start' 'Checking Windows Terminal and starting the tray...' })
$ui.Startup.Add_Click({ Update-RichyPath; Run-Task startup 'Richy.cmd manage --tray startup' 'Checking Windows Terminal and adding shortcuts...' })
$ui.Remove.Add_Click({ Run-Task remove 'Richy.cmd launcher uninstall' 'Removing tray shortcuts...' })
$win.Add_Closing({ param($sender,$eventArgs)
    if ($script:task) { $eventArgs.Cancel = $true; Feedback 'Wait for the current action to finish. You can cancel interactive prompts in their terminal.' }
})
$win.Add_ContentRendered({ Inspect-PC })
[void]$win.ShowDialog()
