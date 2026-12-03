$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$ComposeArgs = @(
    "compose",
    "-f", "docker-compose.yml",
    "-f", "docker-compose.dashboard.yml",
    "stop", "dashboard"
)
& docker @ComposeArgs
if ($LASTEXITCODE -ne 0) {
    throw "Could not stop the dashboard service."
}

Write-Host "RetailPulse Analytics Dashboard stopped. Airflow and PostgreSQL are untouched." -ForegroundColor Green
