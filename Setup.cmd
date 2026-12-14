@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0"
set "INSTALL="
set "PLAN="
if /i "%~1"=="--install" set "INSTALL=1"
if /i "%~1"=="--plan" set "PLAN=1"
if /i "%~1"=="--tools" set "INSTALL=1"
set "PATH=%ProgramFiles%\Git\cmd;%ProgramFiles%\GitHub CLI;%ProgramFiles%\nodejs;%LOCALAPPDATA%\Programs\Python\Python313;%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
if "%~1"=="" goto :manager
call :need git.exe Git.Git || goto :error
call :need gh.exe GitHub.cli || goto :error
call :python
if errorlevel 1 (
    call :package Python.Python.3.13 || goto :error
    if defined PLAN (
        call :need npm.cmd OpenJS.NodeJS.LTS
        call :need ffmpeg.exe Gyan.FFmpeg
        echo Install Python to inspect client and library requirements.
        popd
        exit /b 0
    )
    call :python
    if errorlevel 1 goto :refresh
)
if defined PLAN goto :plan
if defined INSTALL (
    call :need npm.cmd OpenJS.NodeJS.LTS || goto :error
    call :need ffmpeg.exe Gyan.FFmpeg || goto :error
)
if /i "%~1"=="--tools" goto :success
gh auth status --hostname github.com >nul 2>&1
if errorlevel 1 (
    echo Sign in to your GitHub account before continuing.
    gh auth login --hostname github.com --web || goto :error
)
call Richy.cmd setup %*
if errorlevel 1 goto :error
call Richy.cmd setup --check
if errorlevel 1 goto :error
echo Setup confirmed. Run Richy.cmd start to begin.
:success
popd
exit /b 0
:manager
powershell.exe -NoLogo -NoProfile -NonInteractive -STA -Command "& ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $pwd '_tools\Manager.ps1'))))"
if errorlevel 1 (
    echo Richy Manager did not start. Run Setup.cmd --plan for diagnostics.
    pause
    goto :error
)
goto :success
:python
where py.exe >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys;sys.exit(sys.version_info[:2] < (3,12))" >nul 2>&1
) else (
    python -c "import sys;sys.exit(sys.version_info[:2] < (3,12))" >nul 2>&1
)
exit /b %errorlevel%
:need
where %1 >nul 2>&1 && exit /b 0
call :package %2 || exit /b 1
if defined PLAN exit /b 0
where %1 >nul 2>&1 || goto :refresh
exit /b 0
:package
echo Missing %1
if defined PLAN exit /b 0
if not defined INSTALL (
    echo Use Setup.cmd --install to install missing dependencies.
    exit /b 1
)
winget install --id %1 --exact --source winget
exit /b %errorlevel%
:refresh
echo Reopen your terminal after installation and rerun Setup.cmd. Python 3.12 or later is required.
exit /b 1
:plan
call Richy.cmd setup %*
set "RC=%errorlevel%"
popd
exit /b %RC%
:error
popd
exit /b 1
