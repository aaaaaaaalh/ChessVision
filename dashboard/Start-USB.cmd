@echo off
cd /d "%~dp0"
set "PY=..\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
echo ChessVision V1 - Local Windows USB lab
echo The local service stays running. Exit from System Settings.
"%PY%" -B launch.py
if errorlevel 1 pause
