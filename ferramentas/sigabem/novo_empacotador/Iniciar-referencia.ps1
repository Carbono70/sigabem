$ErrorActionPreference = 'Stop'
$referenceRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$referenceData = Join-Path $referenceRoot 'dados\novo-empacotador'
New-Item -ItemType Directory -Path $referenceData -Force | Out-Null
try {
    $referenceHealth = Invoke-RestMethod 'http://127.0.0.1:8787/api/reference-health' -TimeoutSec 2
    if ($referenceHealth.service -eq 'sigabem-production-reference-local' -and $referenceHealth.local_only) { Write-Output 'http://127.0.0.1:8787'; return }
    throw 'A porta 8787 está ocupada por outro serviço.'
} catch { if ($_.Exception.Message -like '*ocupada*') { throw } }
$referencePython = Join-Path $referenceRoot 'runtime\python\python.exe'
$referenceScript = Join-Path $PSScriptRoot 'reference_server.py'
$referenceProcess = Start-Process -FilePath $referencePython -ArgumentList @('"'+$referenceScript+'"') -WorkingDirectory $referenceRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $referenceData 'reference.stdout.log') -RedirectStandardError (Join-Path $referenceData 'reference.stderr.log')
$referenceProcess.Id | Set-Content -LiteralPath (Join-Path $referenceData 'reference.pid')
Write-Output 'http://127.0.0.1:8787'
