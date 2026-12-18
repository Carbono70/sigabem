$ErrorActionPreference = 'Stop'
$appRoot = Join-Path $PSScriptRoot 'frontend-validation'
$reportPath = Join-Path $appRoot '.lovable/pwa-output.json'
if (-not (Test-Path -LiteralPath $reportPath)) { throw 'A versão local precisa ser compilada antes de iniciar.' }
$alreadyRunning = $false
try {
    $reply = Invoke-WebRequest -Uri 'http://127.0.0.1:4173/' -TimeoutSec 2
    $alreadyRunning = $reply.StatusCode -eq 200
} catch {}
if (-not $alreadyRunning) {
    $nodeCampus = (Get-Command node -ErrorAction Stop).Source
    Start-Process -FilePath $nodeCampus -ArgumentList 'scripts/serve-production.mjs' -WorkingDirectory $appRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $PSScriptRoot 'build/app-local.log') -RedirectStandardError (Join-Path $PSScriptRoot 'build/app-local-error.log') | Out-Null
}
if (-not $alreadyRunning) {
    for ($attemptSigaBem = 0; $attemptSigaBem -lt 10; $attemptSigaBem++) {
        try { $reply = Invoke-WebRequest -Uri 'http://127.0.0.1:4173/' -TimeoutSec 2; if ($reply.StatusCode -eq 200) { $alreadyRunning = $true; break } } catch {}
        Start-Sleep -Milliseconds 200
    }
    if (-not $alreadyRunning) { throw 'O servidor não iniciou. Confira build/app-local-error.log e compile novamente se os arquivos de produção estiverem incompletos.' }
}
Write-Output 'SigaBem local: http://127.0.0.1:4173/'
Write-Output 'Em Mapas, importe build/interface-test-ab/SigaBem-prototipo-fluxo-A-B.zip.'
