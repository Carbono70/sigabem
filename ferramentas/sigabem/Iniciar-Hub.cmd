@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0hub\Iniciar.ps1"
if errorlevel 1 pause
