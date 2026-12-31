@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Please install requirements-desktop.txt in .venv first. See docs/desktop.md
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m finagent.desktop setup
