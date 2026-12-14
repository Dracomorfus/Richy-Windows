# Read the installed paths into this process only. A child WinGet process cannot
# update the environment inherited by an already running setup window.
function Update-RichyPath {
    $paths = [Collections.Generic.List[string]]::new()
    $seen = @{}
    $sources = @($env:Path, [Environment]::GetEnvironmentVariable('Path','Machine'),
                 [Environment]::GetEnvironmentVariable('Path','User'))
    foreach ($source in $sources) {
        if (!$source) { continue }
        foreach ($entry in [Environment]::ExpandEnvironmentVariables($source).Split(';')) {
            $dir = $entry.Trim().Trim('"')
            if ($dir -match '^(?:[A-Za-z]:[\\/]|\\\\)' -and !$seen[$dir]) {
                $paths.Add($dir)
                $seen[$dir] = $true
            }
        }
    }
    foreach ($line in [IO.File]::ReadAllLines((Join-Path $PWD '_tools\WindowsPaths.txt'))) {
        $key,$suffix = $line.Split('/',2)
        $base = [Environment]::GetEnvironmentVariable($key)
        if (!$base) { continue }
        $dir = [IO.Path]::Combine($base,$suffix.Replace('/','\'))
        if (!$seen[$dir] -and [IO.Directory]::Exists($dir)) {
            $paths.Add($dir)
            $seen[$dir] = $true
        }
    }
    $env:Path = $paths -join ';'
}

function Test-RichyTool($name) {
    if ($name -eq 'python') {
        & .\Richy.cmd --check-python *> $null
        return ($LASTEXITCODE -eq 0)
    }
    return [bool](Get-Command $name -CommandType Application -ErrorAction SilentlyContinue)
}

function Install-RichyTools($mode) {
    $ErrorActionPreference = 'Stop'
    Update-RichyPath
    $packages = [ordered]@{'git.exe'='Git.Git';'gh.exe'='GitHub.cli';python='Python.Python.3.13'}
    if ($mode -ne 'check') {
        $packages['npm.cmd'] = 'OpenJS.NodeJS.LTS'
        $packages['ffmpeg.exe'] = 'Gyan.FFmpeg'
    }
    foreach ($name in $packages.Keys) {
        if (Test-RichyTool $name) { continue }
        $id = $packages[$name]
        Write-Host "Missing $id"
        if ($mode -eq 'plan') { continue }
        if ($mode -eq 'check') { throw 'Run Setup.cmd --install to install missing dependencies.' }
        & winget.exe install --id $id --exact --source winget
        $result = $LASTEXITCODE
        Update-RichyPath
        if (!(Test-RichyTool $name)) {
            throw "Could not locate $name after installing $id (WinGet exit $result). Check the installer output and retry."
        }
    }
    if ($mode -eq 'plan') {
        if (!(Test-RichyTool 'python')) {
            Write-Host 'Install Python 3.12 or newer to inspect client and library requirements.'
            exit 42
        }
        return
    }
    if ($mode -eq 'tools') { return }
    # Windows PowerShell can promote redirected native stderr to a terminating error.
    $ErrorActionPreference = 'Continue'
    & gh.exe auth status --hostname github.com *> $null
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -ne 0) {
        & gh.exe auth login --hostname github.com --web
        if ($LASTEXITCODE -ne 0) { throw 'GitHub sign-in did not finish.' }
    }
}
