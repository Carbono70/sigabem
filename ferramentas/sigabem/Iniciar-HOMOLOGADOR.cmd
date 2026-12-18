@echo off
cd /d "%~dp0"
if exist "homologador\.venv\Scripts\python.exe" (
  "homologador\.venv\Scripts\python.exe" homologador\run.py --open
) else if exist "campus_app\.venv\Scripts\python.exe" (
  "campus_app\.venv\Scripts\python.exe" homologador\run.py --open
) else (
  python homologador\run.py --open
)
if errorlevel 1 pause
