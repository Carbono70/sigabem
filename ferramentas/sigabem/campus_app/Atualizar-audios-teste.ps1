$ErrorActionPreference = 'Stop'
$pythonSigaBem = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
& $pythonSigaBem -X utf8 (Join-Path $PSScriptRoot 'build_interface_test.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar o pacote de teste.' }
& $pythonSigaBem -X utf8 (Join-Path $PSScriptRoot 'prepare_pilot_ab.py')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar a página de escuta.' }
Write-Output 'Áudios gerados localmente. Importe build/interface-test-ab/SigaBem-teste-interface-A-B.zip na seção Mapa do aplicativo.'
