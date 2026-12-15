@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
  python -m consensus web --open --port 0
) else (
  py -3 -m consensus web --open --port 0
)
if errorlevel 1 (
  echo Please install Python 3.10 or newer and try again.
  pause
)
