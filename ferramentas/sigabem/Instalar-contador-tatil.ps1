$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$toolRoot=Join-Path $projectRoot 'video_tatil'
$taskPython=Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
if(-not(Test-Path -LiteralPath $taskPython)){$taskPython=(Get-Command python -ErrorAction Stop).Source}
$venvPython=Join-Path $toolRoot '.venv\Scripts\python.exe'
if(-not(Test-Path -LiteralPath $venvPython)){& $taskPython -m venv (Join-Path $toolRoot '.venv');if($LASTEXITCODE -ne 0){throw 'Falha ao criar o ambiente Python.'}}
& $venvPython -m pip install --disable-pip-version-check -r (Join-Path $toolRoot 'requirements.txt')
if($LASTEXITCODE -ne 0){throw 'Instalação incompleta. Confira a conexão com a internet.'}
Write-Host 'Instalação concluída. Abra Iniciar-contador-tatil.cmd.'
