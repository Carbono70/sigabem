@echo off
cd /d "%~dp0"
".venv-audition\Scripts\python.exe" audition_free_voices.py
if errorlevel 1 (
  echo A geracao falhou. Confira a mensagem acima.
  pause
  exit /b 1
)
start "" "build\voice-audition-free\index.html"
