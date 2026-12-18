$ErrorActionPreference = 'Stop'
$pythonCampus = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $pythonCampus -X utf8 (Join-Path $PSScriptRoot 'compare_voices.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar comparação de vozes.' }
Write-Output (Join-Path $PSScriptRoot 'build/voice-comparison/index.html')
