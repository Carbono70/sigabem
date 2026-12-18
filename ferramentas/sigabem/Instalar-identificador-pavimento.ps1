$ErrorActionPreference='Stop'
$pavementRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$pavementPython=Join-Path $pavementRoot 'video_tatil/.venv/Scripts/python.exe'
if(-not (Test-Path -LiteralPath $pavementPython)){throw 'Instale primeiro a Vistoria Tátil.'}
& $pavementPython -m pip install -r (Join-Path $pavementRoot 'video_tatil/requirements-pavement.txt')
if($LASTEXITCODE -ne 0){throw 'Não foi possível instalar as dependências.'}
& $pavementPython (Join-Path $pavementRoot 'video_tatil/tools/install_pavement_model.py')
if($LASTEXITCODE -ne 0){throw 'Não foi possível baixar o modelo.'}
Write-Host 'Modelo instalado. As análises seguintes funcionam offline, sem envio de vídeos.'
