@echo off
setlocal
pushd "%~dp0"
where git.exe >nul 2>&1 || goto :deps
where gh.exe >nul 2>&1 || goto :deps
where py.exe >nul 2>&1 || where python.exe >nul 2>&1 || goto :deps
gh auth status --hostname github.com >nul 2>&1
if errorlevel 1 (
    echo Sign in to your GitHub account before continuing.
    gh auth login --hostname github.com --web || goto :error
)
call Richy.cmd setup %*
if errorlevel 1 goto :error
call Richy.cmd setup --check
if errorlevel 1 goto :error
echo Setup confirmed. Run Richy.cmd start after installing your preferred model client.
popd
exit /b 0
:deps
echo Install Git, GitHub CLI and Python 3.12 or later using the commands in README.md.
:error
popd
exit /b 1
