@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  echo Please install requirements-desktop.txt in .venv first. See docs/desktop.md
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m finagent.desktop open
if errorlevel 1 pause
