$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $projectRoot 'data\server.pid'
if (Test-Path -LiteralPath $pidFile) {
    $appProcessId = [int](Get-Content -LiteralPath $pidFile)
    $appProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $appProcessId" -ErrorAction SilentlyContinue
    $expectedScript = Join-Path $projectRoot 'server.py'
    if ($appProcess -and $appProcess.CommandLine.Contains($expectedScript)) { Stop-Process -Id $appProcessId }
}
