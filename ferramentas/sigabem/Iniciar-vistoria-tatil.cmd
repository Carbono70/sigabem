@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Iniciar-vistoria-tatil.ps1"
if errorlevel 1 pause
