@echo off
setlocal
set "SIGABEM_AUDIOQA_ROOT=%~dp0..\..\..\.."
if "%~2"=="" (
  echo Uso: Conferir-audios-local.cmd caminho-do-cases.json pasta-de-relatorio
  exit /b 2
)
"%SIGABEM_AUDIOQA_ROOT%\runtime\envs\audioqa\Scripts\python.exe" -B "%~dp0audio_quality.py" "%~1" --output "%~2"
exit /b %errorlevel%
