@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" goto :run
echo ERROR: project virtual environment not found (.venv).
echo Run START_NEURODRIVE.bat once first to set it up.
pause
exit /b 1

:run
title NeuroDrive Review
".venv\Scripts\python.exe" start.py --review
if errorlevel 1 pause
