$ErrorActionPreference = 'Stop'
$appRoot = $PSScriptRoot
$pidFile = Join-Path $appRoot 'data\server.pid'
if (Test-Path -LiteralPath $pidFile) {
    $savedPid = [int](Get-Content -LiteralPath $pidFile)
    $runningProcess = Get-CimInstance Win32_Process -Filter "ProcessId = $savedPid"
    $expectedScript = Join-Path $appRoot 'server.py'
    if ($runningProcess -and $runningProcess.CommandLine -like "*$expectedScript*" -and $runningProcess.CommandLine -like '*--port 8877*') {
        Stop-Process -Id $savedPid
        Remove-Item -LiteralPath $pidFile
    }
}
