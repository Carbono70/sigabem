@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0revisor\Iniciar.ps1"
if errorlevel 1 pause
