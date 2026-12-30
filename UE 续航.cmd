@echo off
setlocal
where py >nul 2>nul
if not errorlevel 1 (
  start "" pyw -3 "%~dp0server\dashboard_server.py" --tray
  exit /b
)
where pythonw >nul 2>nul
if not errorlevel 1 (
  start "" pythonw "%~dp0server\dashboard_server.py" --tray
  exit /b
)
echo Python 3.11+ was not found. Run install.cmd first.
pause
