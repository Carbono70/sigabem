$ErrorActionPreference = 'Stop'
$log = Join-Path $PSScriptRoot '..\..\..\dados\hub\logs\disponibilidade.log'
while ($true) {
    try {
        & (Join-Path $PSScriptRoot 'Iniciar.ps1') -NoBrowser | Out-Null
    } catch {
        Add-Content -LiteralPath $log -Value ('{0:o} {1}' -f (Get-Date), $_.Exception.Message)
    }
    Start-Sleep -Seconds 30
}
