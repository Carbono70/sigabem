@echo off
setlocal
"%~dp0runtime\python\python.exe" -B "%~dp0configurar.py" --verificar %*
if errorlevel 1 pause
