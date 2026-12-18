param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$baseDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$studioDirectory = Join-Path $baseDirectory 'preparador'
$runtimePython = Join-Path $baseDirectory '.venv-audition\Scripts\python.exe'
$localUrl = 'http://127.0.0.1:8775'
if (-not (Test-Path -LiteralPath $runtimePython)) { throw 'Ambiente de voz local ausente: campus_app/.venv-audition.' }
$ready = $false
try { $response = Invoke-RestMethod "$localUrl/api/health" -TimeoutSec 2; $ready = $response.app_id -eq 'sigabem-preparador' } catch {}
if (-not $ready) {
    $workspaceDirectory = Join-Path $studioDirectory 'workspace'
    New-Item -ItemType Directory -Path $workspaceDirectory -Force | Out-Null
    $serverScript = Join-Path $studioDirectory 'server.py'
    $serverArguments = '"' + $serverScript + '" --port 8775'
    $process = Start-Process -FilePath $runtimePython -ArgumentList $serverArguments -WorkingDirectory $studioDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $workspaceDirectory 'server.log') -RedirectStandardError (Join-Path $workspaceDirectory 'server-errors.log') -PassThru
    $process.Id | Set-Content -LiteralPath (Join-Path $workspaceDirectory 'server.pid')
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try { $response = Invoke-RestMethod "$localUrl/api/health" -TimeoutSec 2; $ready = $response.app_id -eq 'sigabem-preparador'; if ($ready) { break } } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'Preparador não iniciou. Consulte preparador/workspace/server-errors.log. A porta 8775 pode estar ocupada.' }
}
if (-not $NoBrowser) { Start-Process $localUrl }
Write-Output $localUrl
