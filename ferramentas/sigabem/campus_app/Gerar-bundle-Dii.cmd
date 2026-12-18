@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  echo Uso: Gerar-bundle-Dii.cmd NOVA_VERSAO
  echo Exemplo: Gerar-bundle-Dii.cmd 0.6.2237-2
  echo Usa a base congelada 0.5.2237-1 e nao recompila o mapa.
  exit /b 1
)
".venv\Scripts\python.exe" "build_voice_bundle.py" --version "%~1"
exit /b %ERRORLEVEL%
