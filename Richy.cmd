@echo off
setlocal
set "PYTHONUTF8=1"
where py.exe >nul 2>&1
if errorlevel 1 (
  python "%~dp0richy.py" %*
) else (
  py -3 "%~dp0richy.py" %*
)
exit /b %errorlevel%
