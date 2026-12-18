param([int]$Port=8786)
$ErrorActionPreference='Stop'
$url="http://127.0.0.1:$Port"
try {
    $status=Invoke-RestMethod "$url/api/preview-health" -TimeoutSec 2
    if($status.service -eq 'sigabem-homologacao-novo-empacotador'){Write-Output "$url/homologacao/candidatos";exit 0}
    throw 'A porta está ocupada por outro serviço.'
} catch { if($_.Exception.Message -like '*ocupada*'){throw} }
$projectRoot=(Resolve-Path (Join-Path $PSScriptRoot '..\..\..\..')).Path
$runtime=Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
if(-not (Test-Path -LiteralPath $runtime)){throw 'Node preparado não encontrado.'}
if(-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.lovable\pwa-output.json'))){throw 'Execute o build local antes de iniciar.'}
$logs=Join-Path $projectRoot 'dados\novo-empacotador\homologacao-app'
New-Item -ItemType Directory -Path $logs -Force | Out-Null
$env:SIGABEM_HOMOLOGATION_PORT="$Port"
$process=Start-Process -FilePath $runtime -ArgumentList 'scripts/serve-production.mjs' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logs 'stdout.log') -RedirectStandardError (Join-Path $logs 'stderr.log')
$process.Id | Set-Content -LiteralPath (Join-Path $logs 'service.pid')
for($attempt=0;$attempt -lt 25;$attempt++){
    Start-Sleep -Milliseconds 200
    try{$status=Invoke-RestMethod "$url/api/preview-health" -TimeoutSec 1;if($status.service -eq 'sigabem-homologacao-novo-empacotador'){Write-Output "$url/homologacao/candidatos";exit 0}}catch{}
}
throw 'O serviço local não respondeu; consulte os logs da homologação-app.'
