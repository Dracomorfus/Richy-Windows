$ErrorActionPreference = 'Stop'
$req = [Console]::In.ReadToEnd() | ConvertFrom-Json
$wsh = New-Object -ComObject WScript.Shell
$links = @(
    @{Path = (Join-Path ([Environment]::GetFolderPath('Programs')) 'Richy.lnk'); Enabled = $req.install; Args = $req.menu},
    @{Path = (Join-Path ([Environment]::GetFolderPath('Startup')) 'Richy tray.lnk'); Enabled = ($req.install -and $req.startup); Args = $req.start}
)
foreach ($entry in $links) {
    $link = $wsh.CreateShortcut($entry.Path)
    if ((Test-Path -LiteralPath $entry.Path) -and $link.Description -ne $req.owner) {
        throw "A different shortcut already uses $($entry.Path)."
    }
}
foreach ($entry in $links) {
    if ($entry.Enabled) {
        $link = $wsh.CreateShortcut($entry.Path)
        $link.TargetPath = $req.python
        $link.Arguments = $entry.Args
        $link.Description = $req.owner
        $link.WorkingDirectory = $req.root
        $link.Save()
    } elseif (Test-Path -LiteralPath $entry.Path) {
        [IO.File]::Delete($entry.Path)
    }
}
@{start_menu = $links[0].Enabled; startup = $links[1].Enabled} | ConvertTo-Json -Compress
