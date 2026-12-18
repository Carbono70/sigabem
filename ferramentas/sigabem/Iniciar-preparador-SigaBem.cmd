@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0campus_app\Iniciar-preparador.ps1"
if errorlevel 1 pause
