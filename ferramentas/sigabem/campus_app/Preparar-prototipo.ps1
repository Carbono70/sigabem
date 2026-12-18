$ErrorActionPreference = 'Stop'
$pythonCampus = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $pythonCampus)) { throw 'Ambiente local ausente. Consulte LEIA-ME.txt.' }
& $pythonCampus -X utf8 (Join-Path $PSScriptRoot 'compile_map.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha na leitura e compilação do mapa.' }
& $pythonCampus -X utf8 (Join-Path $PSScriptRoot 'generate_audio.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha na geração local de áudio.' }
& $pythonCampus -X utf8 (Join-Path $PSScriptRoot 'package_bundle.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha na validação e montagem do pacote.' }
Write-Output 'Pacote de laboratório pronto. Nenhum trajeto foi aprovado automaticamente.'
