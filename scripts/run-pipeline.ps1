$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$running = docker compose ps --status running --services
if ($LASTEXITCODE -ne 0 -or $running -notcontains 'airflow-scheduler') {
    throw 'RetailPulse is not running. Start it first with .\scripts\start.ps1'
}

Write-Host 'Waiting for the DAG processor to register the pipeline...' -ForegroundColor Cyan
$found = $false
for ($i = 0; $i -lt 24; $i++) {
    $list = docker compose exec -T airflow-scheduler airflow dags list --output json 2>$null
    if ($LASTEXITCODE -eq 0 -and ($list -join "`n") -match 'retail_analytics_pipeline') {
        $found = $true
        break
    }
    Start-Sleep -Seconds 5
}
if (-not $found) { throw 'The DAG was not registered. Inspect docker compose logs airflow-dag-processor.' }

Write-Host 'Unpausing and triggering retail_analytics_pipeline...' -ForegroundColor Cyan
docker compose exec -T airflow-scheduler airflow dags unpause retail_analytics_pipeline --yes
if ($LASTEXITCODE -ne 0) { throw 'Could not unpause the DAG.' }
docker compose exec -T airflow-scheduler airflow dags trigger retail_analytics_pipeline
if ($LASTEXITCODE -ne 0) { throw 'Could not trigger the DAG.' }

Write-Host ''
Write-Host 'Pipeline triggered. Follow its progress in the Airflow UI:' -ForegroundColor Green
Write-Host 'http://localhost:8080'
Write-Host 'The first run loads a 30-day sample history; later daily runs append one-day batches.'
