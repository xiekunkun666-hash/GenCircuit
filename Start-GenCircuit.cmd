@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo Create the project environment first. See README.md.
    pause
    exit /b 1
)
start "GenCircuit" ".venv\Scripts\pythonw.exe" -m gencircuit gui %*
