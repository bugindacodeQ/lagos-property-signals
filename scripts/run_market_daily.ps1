$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw "Create the project virtual environment first: py -m venv .venv"
}
Push-Location $projectRoot
try {
    & $python -m property_signals.cli crawl-source sources/npc_market.json --max-pages 20
    if ($LASTEXITCODE -ne 0) { throw 'Source crawl failed' }
    & $python -m property_signals.cli extract-market --max-age-hours 48
    if ($LASTEXITCODE -ne 0) { throw 'Fresh Lagos base extraction failed' }
    & $python -m property_signals.cli extract-market --all-captures
    if ($LASTEXITCODE -ne 0) { throw 'Market segment extraction failed' }
    & $python -m property_signals.cli publish-market --parquet
    if ($LASTEXITCODE -ne 0) { throw 'Market release failed' }
    & $python -m property_signals.cli health-check
    if ($LASTEXITCODE -ne 0) { throw 'Market health check failed' }
}
finally {
    Pop-Location
}
