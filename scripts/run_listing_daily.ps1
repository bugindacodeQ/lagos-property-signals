param(
    [Parameter(Mandatory = $true)][string]$ConfigPath,
    [string]$S3Bucket
)
$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) { throw 'Project virtual environment is missing' }
$ConfigPath = (Resolve-Path -LiteralPath $ConfigPath).Path
$Config = Get-Content -LiteralPath $ConfigPath -Raw | ConvertFrom-Json
if (-not $Config.source_id) { throw 'Feed config needs a source_id' }
$Common = @()
if ($S3Bucket) { $Common = @('--s3-bucket', $S3Bucket) }
Push-Location $ProjectRoot
try {
    & $Python -m property_signals.cli pull-partner-csv $ConfigPath @Common
    if ($LASTEXITCODE -ne 0) { throw 'Partner feed collection failed' }
    & $Python -m property_signals.cli publish-listings $Config.source_id --parquet @Common
    if ($LASTEXITCODE -ne 0) { throw 'Listing release failed' }
    & $Python -m property_signals.cli health-check --require-listings
    if ($LASTEXITCODE -ne 0) { throw 'Listing product health check failed' }
} finally {
    Pop-Location
}
