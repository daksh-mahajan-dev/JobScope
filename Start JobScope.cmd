@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please create the JobScope Python environment and install requirements first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" start_jobscope.py
if errorlevel 1 pause
