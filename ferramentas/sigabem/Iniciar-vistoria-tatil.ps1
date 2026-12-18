param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
& (Join-Path $projectRoot 'Iniciar-contador-tatil.ps1') -NoBrowser
if(-not $NoBrowser){Start-Process 'http://127.0.0.1:8766/'}
Write-Host 'Vistoria Tatil pronta: http://127.0.0.1:8766/'
