@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" "tools\serve_ipad.py"
) else (
  py -3 "tools\serve_ipad.py"
)
if errorlevel 1 pause
