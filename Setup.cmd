@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0"
set "INSTALL="
set "PLAN="
if /i "%~1"=="--install" set "INSTALL=1"
if /i "%~1"=="--plan" set "PLAN=1"
if not defined PLAN if not defined INSTALL if "%~1"=="" (
    echo Richy for Windows - guided setup
    echo Core tools are Git, GitHub CLI, Python 3.12+, Node, FFmpeg and a model client.
    echo Optional services, backups, updates and virtual machines remain disabled.
    choice /M "Install missing development tools and private Python libraries"
    if not errorlevel 2 set "INSTALL=1"
)
set "PATH=%ProgramFiles%\Git\cmd;%ProgramFiles%\GitHub CLI;%ProgramFiles%\nodejs;%LOCALAPPDATA%\Programs\Python\Python313;%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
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
gh auth status --hostname github.com >nul 2>&1
if errorlevel 1 (
    echo Sign in to your GitHub account before continuing.
    gh auth login --hostname github.com --web || goto :error
)
if defined INSTALL if "%~1"=="" (
    call Richy.cmd setup --install --guide
) else (
    call Richy.cmd setup %*
)
if not defined INSTALL call Richy.cmd setup %*
if errorlevel 1 goto :error
call Richy.cmd setup --check
if errorlevel 1 goto :error
echo Setup confirmed. Run Richy.cmd start to begin.
if "%~1"=="" (
    choice /M "Add Richy to Start and run the tray with global shortcuts at sign-in"
    if not errorlevel 2 (
        call :need wt.exe Microsoft.WindowsTerminal || goto :error
        call Richy.cmd launcher install --startup || goto :error
    )
)
popd
exit /b 0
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
