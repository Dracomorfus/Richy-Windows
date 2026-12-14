@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONUTF8=1"
set "RICHY_PY="
if not defined RICHY_LOCAL set "RICHY_LOCAL=%LOCALAPPDATA%\RichyWindows"
if exist "%RICHY_LOCAL%\runtime\Scripts\python.exe" set "RICHY_PY=%RICHY_LOCAL%\runtime\Scripts\python.exe"
if defined RICHY_PY goto :run
if exist "%LocalAppData%\Programs\Python\Python313\python.exe" set "RICHY_PY=%LocalAppData%\Programs\Python\Python313\python.exe"
if defined RICHY_PY goto :run
where.exe py.exe >nul 2>&1
if not errorlevel 1 (
    py.exe -3 -c "import sys;sys.exit(sys.version_info[:2] < (3,12))" >nul 2>&1
    if not errorlevel 1 goto :launcher
)
for /f "delims=" %%P in ('where.exe python.exe 2^>nul ^| findstr.exe /i /v /l /c:"\Microsoft\WindowsApps\python.exe"') do if not defined RICHY_PY set "RICHY_PY=%%P"
if defined RICHY_PY goto :run
if not "%~1"=="--check-python" echo No usable Python found. Run Setup.cmd to install Python 3.12 or newer. 1>&2
exit /b 1
:launcher
if "%~1"=="--check-python" exit /b 0
py.exe -3 "%~dp0richy.py" %*
exit /b %errorlevel%
:run
if "%~1"=="--check-python" goto :check
"%RICHY_PY%" "%~dp0richy.py" %*
exit /b %errorlevel%
:check
"%RICHY_PY%" -c "import sys;sys.exit(sys.version_info[:2] < (3,12))" >nul 2>&1
exit /b %errorlevel%
