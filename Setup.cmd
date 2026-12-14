@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0"
if "%~1"=="" goto :manager
set "RICHY_MODE=check"
if /i "%~1"=="--install" set "RICHY_MODE=install"
if /i "%~1"=="--plan" set "RICHY_MODE=plan"
if /i "%~1"=="--tools" set "RICHY_MODE=tools"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Command ". ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $pwd '_tools\Prerequisites.ps1')))); Install-RichyTools $env:RICHY_MODE"
if "%errorlevel%"=="42" if "%RICHY_MODE%"=="plan" goto :success
if errorlevel 1 goto :error
if "%RICHY_MODE%"=="tools" goto :success
call Richy.cmd setup %*
if errorlevel 1 goto :error
if "%RICHY_MODE%"=="plan" goto :success
call Richy.cmd setup --check
if errorlevel 1 goto :error
echo Setup confirmed. Run Richy.cmd start to begin.
:success
popd
exit /b 0
:manager
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -STA -Command "& ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $pwd '_tools\Manager.ps1'))))"
if errorlevel 1 (
    echo Richy Manager did not start. Run Setup.cmd --plan for diagnostics.
    pause
    goto :error
)
goto :success
:error
popd
exit /b 1
