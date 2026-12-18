param([switch]$NoBrowser)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$toolRoot=Join-Path $projectRoot 'video_tatil'
$taskData=Join-Path $projectRoot 'data\video-tatil'
$venvPython=Join-Path $toolRoot '.venv\Scripts\python.exe'
$taskUrl='http://127.0.0.1:8766'
if(-not(Test-Path -LiteralPath $venvPython)){& (Join-Path $projectRoot 'Instalar-contador-tatil.ps1')}
& $venvPython -c 'import cv2, numpy, scipy, imageio_ffmpeg, reportlab, PIL'
if($LASTEXITCODE -ne 0){throw 'Bibliotecas incompletas. Execute Instalar-contador-tatil.ps1.'}
New-Item -ItemType Directory -Force -Path $taskData | Out-Null
$ready=$false
try{$reply=Invoke-RestMethod -Uri "$taskUrl/api/status" -TimeoutSec 2;$ready=($reply.app -eq 'contador-tatil' -and $reply.data_directory -eq $taskData)}catch{}
if(-not $ready){
    $arguments='-m tatil serve --port 8766 --data "'+$taskData+'"'
    $taskProcess=Start-Process -FilePath $venvPython -ArgumentList $arguments -WorkingDirectory $toolRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $taskData 'server.log') -RedirectStandardError (Join-Path $taskData 'server-errors.log') -PassThru
    $taskProcess.Id | Set-Content -LiteralPath (Join-Path $taskData 'server.pid')
    for($attempt=0;$attempt -lt 40;$attempt++){
        try{$reply=Invoke-RestMethod -Uri "$taskUrl/api/status" -TimeoutSec 2;$ready=($reply.app -eq 'contador-tatil' -and $reply.data_directory -eq $taskData);if($ready){break}}catch{}
        Start-Sleep -Milliseconds 300
    }
    if(-not $ready){throw 'Não foi possível abrir o contador. Consulte data\video-tatil\server-errors.log.'}
}
if(-not $NoBrowser){Start-Process $taskUrl}
Write-Host "Contador pronto: $taskUrl"
