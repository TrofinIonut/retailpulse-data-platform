$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not (Test-Path ".\data\reports\latest.json")) {
    throw "Missing data\reports\latest.json. Run the RetailPulse Airflow pipeline first."
}
if (-not (Test-Path ".\data\reports\latest_daily_sales.csv")) {
    throw "Missing data\reports\latest_daily_sales.csv. Run the RetailPulse Airflow pipeline first."
}

docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running. Start Docker Desktop and try again."
}

Write-Host "Building and starting the RetailPulse Analytics Dashboard..." -ForegroundColor Cyan
$ComposeArgs = @(
    "compose",
    "-f", "docker-compose.yml",
    "-f", "docker-compose.dashboard.yml",
    "up", "-d", "--build", "dashboard"
)
& docker @ComposeArgs
if ($LASTEXITCODE -ne 0) {
    throw "Dashboard startup failed. Inspect with: docker compose -f docker-compose.yml -f docker-compose.dashboard.yml logs dashboard"
}

Write-Host ""
Write-Host "RetailPulse Analytics is starting at http://localhost:8501" -ForegroundColor Green
Write-Host "The dashboard reads data\reports in read-only mode; it does not modify the warehouse."
Write-Host "To inspect logs: docker compose -f docker-compose.yml -f docker-compose.dashboard.yml logs -f dashboard"
Write-Host "To stop it: powershell -ExecutionPolicy Bypass -File .\scripts\stop-dashboard.ps1"
