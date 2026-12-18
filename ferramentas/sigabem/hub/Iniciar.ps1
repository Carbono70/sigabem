param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$url = 'http://127.0.0.1:8790'
function Test-Hub {
    try {
        $status = Invoke-RestMethod "$url/api/health" -TimeoutSec 1
        return ($status.app -eq 'sigabem-hub' -and $status.root -eq $PSScriptRoot)
    } catch { return $false }
}
$mutex = New-Object System.Threading.Mutex($false, 'Local\SigaBem-Hub-8790-Start')
$locked = $false
try {
try { $locked = $mutex.WaitOne(15000) } catch [System.Threading.AbandonedMutexException] { $locked = $true }
if (-not $locked) { throw 'Outra inicialização do Hub está em andamento.' }
if (-not (Test-Hub)) {
    $portablePython = Join-Path $PSScriptRoot '..\..\..\runtime\envs\vistoria\Scripts\python.exe'
    $portableNode = Join-Path $PSScriptRoot '..\..\..\runtime\node'
    if (Test-Path -LiteralPath (Join-Path $portableNode 'node.exe')) {
        $env:PATH = $portableNode + ';' + $env:PATH
    }
    $python = Get-Command python.exe -ErrorAction SilentlyContinue
    $executable = if (Test-Path -LiteralPath $portablePython) { $portablePython } elseif ($python) { $python.Source } else { Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' }
    if (-not (Test-Path -LiteralPath $executable)) { throw 'Instale o Python 3.11 ou superior para iniciar o Hub.' }
    $server = Join-Path $PSScriptRoot 'server.py'
    $arguments = '-B -u "' + $server + '"'
    $process = Start-Process -FilePath $executable -ArgumentList $arguments -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    for ($i = 0; $i -lt 25; $i++) {
        if (Test-Hub) { break }
        if ($process.HasExited) { throw 'O Hub encerrou ao iniciar. Confira a porta 8790 e execute python hub/server.py para ver o erro.' }
        Start-Sleep -Milliseconds 300
    }
    if (-not (Test-Hub)) { throw 'O Hub não respondeu na porta 8790.' }
}
} finally {
    if ($locked) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
if (-not $NoBrowser) { Start-Process $url }
Write-Output $url
