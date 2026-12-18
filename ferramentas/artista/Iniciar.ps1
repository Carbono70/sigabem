param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$appRoot = $PSScriptRoot
$localUrl = 'http://127.0.0.1:8877'
$ready = $false
try {
    $state = Invoke-RestMethod -Uri "$localUrl/api/project" -TimeoutSec 2
    if ($state.application -eq 'atelie-gragoata' -and $state.root -eq $appRoot) { $ready = $true }
    else { throw 'A porta 8877 está ocupada por outra aplicação.' }
} catch { if ($_.Exception.Message -match 'ocupada') { throw } }
if (-not $ready) {
    $runtimePython = Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    if (-not (Test-Path -LiteralPath $runtimePython)) { $runtimePython = (Get-Command python -ErrorAction Stop).Source }
    $serverPath = Join-Path $appRoot 'server.py'
    $serverArguments = '"' + $serverPath + '" --port 8877'
    $process = Start-Process -FilePath $runtimePython -ArgumentList $serverArguments -WorkingDirectory $appRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $appRoot 'data\server.log') -RedirectStandardError (Join-Path $appRoot 'data\server-errors.log') -PassThru
    $process.Id | Set-Content -LiteralPath (Join-Path $appRoot 'data\server.pid')
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        try { $state = Invoke-RestMethod -Uri "$localUrl/api/project" -TimeoutSec 2; $ready = $state.application -eq 'atelie-gragoata' -and $state.root -eq $appRoot; if ($ready) { break } } catch {}
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw 'O Ateliê não iniciou. Consulte data\server-errors.log.' }
}
if (-not $NoBrowser) { Start-Process $localUrl }
