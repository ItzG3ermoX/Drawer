@echo off
cd /d "%~dp0"
title Drawer
fc /b requirements.txt .venv\ready >nul 2>nul && goto run
echo Setting up Drawer. This is needed only once and after some updates.
if exist .venv rmdir /s /q .venv
py -3 -m venv .venv 2>nul || python -m venv .venv
if errorlevel 1 (
  echo Python was not found. Install it from https://www.python.org/downloads/ and start this again.
  pause
  exit /b 1
)
.venv\Scripts\python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo The setup did not finish. Check the internet connection and start this again.
  pause
  exit /b 1
)
copy /y requirements.txt .venv\ready >nul
:run
.venv\Scripts\python run.py --open
pause
