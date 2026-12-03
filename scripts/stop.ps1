$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot
docker compose down
Write-Host 'RetailPulse containers stopped. Database volumes and Airflow credentials were preserved.' -ForegroundColor Green
