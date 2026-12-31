param(
    [string]$RepositoryUrl = 'https://github.com/bugindacodeQ/lagos-property-signals.git'
)

$ErrorActionPreference = 'Stop'
$projectRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$automationRoot = Join-Path $projectRoot '.tmp\automation-repo'
$logPath = Join-Path $projectRoot '.tmp\market-refresh.log'
New-Item -ItemType Directory -Path (Join-Path $projectRoot '.tmp') -Force | Out-Null
Start-Transcript -Path $logPath -Append | Out-Null

function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program exited with code $LASTEXITCODE"
    }
}

try {
    if (-not (Test-Path (Join-Path $automationRoot '.git'))) {
        Invoke-Checked 'git' @('clone', '--branch', 'main', $RepositoryUrl, $automationRoot)
    }
    Push-Location $automationRoot
    try {
        Invoke-Checked 'git' @('checkout', 'main')
        Invoke-Checked 'git' @('pull', '--ff-only', 'origin', 'main')

        $python = Join-Path $projectRoot '.venv\Scripts\python.exe'
        if (-not (Test-Path $python)) {
            throw 'Project .venv is missing; install the api and parquet extras before scheduling.'
        }
        $previousPythonPath = $env:PYTHONPATH
        $env:PYTHONPATH = Join-Path $automationRoot 'src'
        Invoke-Checked $python @('-m', 'property_signals.cli', 'crawl-source', 'sources/npc_market.json', '--max-pages', '20', '--delay-seconds', '2', '--retry-failed')
        Invoke-Checked $python @('-m', 'property_signals.cli', 'extract-market', '--all-captures', '--max-age-hours', '24')
        Invoke-Checked $python @('-m', 'property_signals.cli', 'publish-market', '--parquet')
        Invoke-Checked $python @('-m', 'property_signals.cli', 'health-check')
        Invoke-Checked $python @('-m', 'dashboard.build_static', '--output', 'public')

        Invoke-Checked 'git' @('add', 'public')
        $stagedFiles = & git diff --cached --name-only
        if ($LASTEXITCODE -ne 0) { throw 'Could not inspect staged release files' }
        if ($stagedFiles) {
            Invoke-Checked 'git' @('-c', 'user.name=Ovie Ohwoka', '-c', 'user.email=ovieohwoka@gmail.com', 'commit', '-m', 'Publish Lagos market snapshot')
            Invoke-Checked 'git' @('push', 'origin', 'main')
        }
        Write-Output 'Market refresh finished successfully.'
    }
    finally {
        $env:PYTHONPATH = $previousPythonPath
        Pop-Location
    }
}
catch {
    Write-Error $_
    exit 1
}
finally {
    Stop-Transcript | Out-Null
}
