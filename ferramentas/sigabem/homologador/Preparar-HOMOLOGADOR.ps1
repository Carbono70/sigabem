$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
# Preparação é a única etapa que pode baixar dependências. A execução não instala nada.
Push-Location $base
try {
    if (!(Test-Path '.venv/Scripts/python.exe')) {
        python -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw 'Não foi possível criar o ambiente Python.' }
    }
    & '.venv/Scripts/python.exe' -m pip install 'numpy==2.5.4'
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar numpy.' }
    foreach ($app in @('sigabem', 'campo')) {
        Push-Location (Join-Path $base "sources/$app")
        try {
            pnpm install --frozen-lockfile --ignore-scripts --store-dir '../../../.pnpm-store'
            if ($LASTEXITCODE -ne 0) { throw "Falha nas dependências de $app." }
        } finally { Pop-Location }
    }
    Push-Location (Join-Path $base 'runtime')
    try {
        pnpm install --frozen-lockfile --ignore-scripts --store-dir '../../.pnpm-store'
        if ($LASTEXITCODE -ne 0) { throw 'Falha no runtime de navegador.' }
    } finally { Pop-Location }
    Write-Host 'Preparação concluída. Use Iniciar-HOMOLOGADOR.cmd na pasta do projeto.'
} finally { Pop-Location }
