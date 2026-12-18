param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$localUrl = 'http://127.0.0.1:8765'
$appReady = $false
try {
    $reply = Invoke-RestMethod -Uri "$localUrl/api/state" -TimeoutSec 2
    $appReady = [bool]($reply.project.id -and $reply.token -and $reply.data_path -eq (Join-Path $projectRoot 'data'))
} catch {}
if (-not $appReady) {
    $runtimePython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if (-not (Test-Path -LiteralPath $runtimePython)) {
        $runtimePython = (Get-Command python -ErrorAction Stop).Source
    }
    $appDataDirectory = Join-Path $projectRoot 'data'
    New-Item -ItemType Directory -Force -Path $appDataDirectory | Out-Null
    $serverScript = Join-Path $projectRoot 'server.py'
    $serverArguments = '"' + $serverScript + '" --port 8765'
    $serverProcess = Start-Process -FilePath $runtimePython -ArgumentList $serverArguments -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $appDataDirectory 'server.log') -RedirectStandardError (Join-Path $appDataDirectory 'server-errors.log') -PassThru
    $serverProcess.Id | Set-Content -LiteralPath (Join-Path $appDataDirectory 'server.pid')
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        try { $reply = Invoke-RestMethod -Uri "$localUrl/api/state" -TimeoutSec 2; $appReady = [bool]($reply.project.id -and $reply.token -and $reply.data_path -eq (Join-Path $projectRoot 'data')); if ($appReady) { break } } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $appReady) { throw "O servidor local não iniciou. Consulte data\server-errors.log." }
}
if (-not $NoBrowser) { Start-Process $localUrl }
