$ErrorActionPreference = 'Stop'
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
$wsh = New-Object -ComObject WScript.Shell
function Shortcut-Label([string]$name) {
    if (!$name -or $name -ceq 'Richy') { return 'Richy' }
    return "$name (Richy)"
}
$label = Shortcut-Label $req.name
$old = Shortcut-Label $req.previous
$links = @(
    @{Folder = ([Environment]::GetFolderPath('Programs')); Suffix = '.lnk'; Enabled = $req.install; Args = $req.menu},
    @{Folder = ([Environment]::GetFolderPath('Startup')); Suffix = ' tray.lnk'; Enabled = ($req.install -and $req.startup); Args = $req.start}
)
foreach ($entry in $links) {
    $entry.Path = Join-Path $entry.Folder ($label + $entry.Suffix)
    if ($req.previous) {
        $entry.Old = Join-Path $entry.Folder ($old + $entry.Suffix)
        $entry.Enabled = (Test-Path -LiteralPath $entry.Old) -and $wsh.CreateShortcut($entry.Old).Description -eq $req.owner
        if (!$entry.Enabled) { continue }
    }
    $link = $wsh.CreateShortcut($entry.Path)
    if ((Test-Path -LiteralPath $entry.Path) -and $link.Description -ne $req.owner) {
        throw "A different shortcut already uses $($entry.Path)."
    }
}
if ($req.icon -and ($links[0].Enabled -or $links[1].Enabled)) {
    Add-Type -TypeDefinition ([IO.File]::ReadAllText((Join-Path $req.root '_tools\Monogram.cs'))) -ReferencedAssemblies System.Drawing
    $icon = [RichyMonogram]::Create($req.initial)
    try { [RichyMonogram]::Write($icon,$req.icon) } finally { $icon.Dispose() }
}
foreach ($entry in $links) {
    if ($entry.Enabled) {
        $link = $wsh.CreateShortcut($entry.Path)
        $link.TargetPath = $req.python
        $link.Arguments = $entry.Args
        $link.Description = $req.owner
        $link.WorkingDirectory = $req.root
        if ($req.icon) { $link.IconLocation = $req.icon + ',0' }
        $link.Save()
    } elseif (!$req.previous -and (Test-Path -LiteralPath $entry.Path)) {
        [IO.File]::Delete($entry.Path)
    }
}
foreach ($entry in $links) {
    if ($req.previous -and $entry.Enabled -and $entry.Old -ne $entry.Path -and
        $wsh.CreateShortcut($entry.Old).Description -eq $req.owner) {
        [IO.File]::Delete($entry.Old)
    }
}
@{start_menu = $links[0].Enabled; startup = $links[1].Enabled} | ConvertTo-Json -Compress
