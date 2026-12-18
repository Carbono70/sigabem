param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$reviewDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectDirectory = Split-Path -Parent $reviewDirectory
$reviewPython = Join-Path $projectDirectory 'campus_app\.venv-audition\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $reviewPython)) { $reviewPython = (Get-Command python -ErrorAction Stop).Source }
$reviewUrl = 'http://127.0.0.1:8776'
$ready = $false
try { $state = Invoke-RestMethod "$reviewUrl/api/state" -TimeoutSec 2; if ($state.app_id -ne 'sigabem-revisor') { throw 'Porta em uso por outro aplicativo.' }; $ready = $true } catch {}
if (-not $ready) {
    $reviewWorkspace = Join-Path $reviewDirectory 'workspace'
    New-Item -ItemType Directory -Force -Path $reviewWorkspace | Out-Null
    $reviewScript = Join-Path $reviewDirectory 'server.py'
    $reviewProcess = Start-Process -FilePath $reviewPython -ArgumentList ('"' + $reviewScript + '" --port 8776') -WorkingDirectory $reviewDirectory -WindowStyle Hidden -RedirectStandardOutput (Join-Path $reviewWorkspace 'server.log') -RedirectStandardError (Join-Path $reviewWorkspace 'server-errors.log') -PassThru
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Milliseconds 300
        try { $state = Invoke-RestMethod "$reviewUrl/api/state" -TimeoutSec 2; $ready = $state.app_id -eq 'sigabem-revisor'; if ($ready) { break } } catch {}
    }
    if (-not $ready) { throw 'Não foi possível iniciar o revisor. Consulte revisor/workspace/server-errors.log.' }
}
if (-not $NoBrowser) { Start-Process $reviewUrl }
Write-Output $reviewUrl
