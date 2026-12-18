param([int]$Port = 8785)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$workspacePath = Join-Path $projectRoot 'dados\novo-empacotador'
$url = "http://127.0.0.1:$Port"
try { & (Join-Path $PSScriptRoot 'Iniciar-referencia.ps1') | Out-Null }
catch { Write-Warning 'A referência de produção local não iniciou. A homologação continua disponível; consulte reference.stderr.log.' }
try {
    $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 2
    if ($health.service -eq 'novo-empacotador' -and $health.workspace -eq $workspacePath) {
        Write-Output $url
        exit 0
    }
    throw 'A porta está ocupada por outra instância. Nenhum serviço foi alterado.'
} catch {
    if ($_.Exception.Message -like '*ocupada*') { throw }
}
$pythonChoices = @(
    (Join-Path $projectRoot 'runtime\python\python.exe'),
    (Join-Path $projectRoot 'runtime\envs\voz\Scripts\python.exe'),
    (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe')
)
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue
if ($pythonCommand) { $pythonChoices += $pythonCommand.Source }
$pythonPath = $pythonChoices | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if (-not $pythonPath) { throw 'Python 3.11 ou superior não encontrado.' }
& $pythonPath -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ requerido"'
if ($LASTEXITCODE -ne 0) { throw 'Selecione Python 3.11 ou superior.' }
New-Item -ItemType Directory -Path $workspacePath -Force | Out-Null
$serverPath = Join-Path $PSScriptRoot 'server.py'
$addressPath = Join-Path $workspacePath 'service.json'
$arguments = @('"' + $serverPath + '"', '--workspace', '"' + $workspacePath + '"', '--port', "$Port", '--address-file', '"' + $addressPath + '"')
$service = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $workspacePath 'service.stdout.log') -RedirectStandardError (Join-Path $workspacePath 'service.stderr.log')
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    Start-Sleep -Milliseconds 200
    try {
        $health = Invoke-RestMethod "$url/api/health" -TimeoutSec 1
        if ($health.service -eq 'novo-empacotador' -and $health.workspace -eq $workspacePath) {
            $service.Id | Set-Content -LiteralPath (Join-Path $workspacePath 'service.pid')
            Write-Output $url
            exit 0
        }
    } catch {}
    $service.Refresh()
    if ($service.HasExited) { break }
}
throw 'O novo serviço não respondeu. Consulte service.stderr.log na sua biblioteca local.'
