@echo off
setlocal
set "PATH=%~dp0runtime\node;%~dp0runtime\envs\vistoria\Scripts;%PATH%"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0ferramentas\sigabem\hub\Iniciar.ps1"
if errorlevel 1 pause
