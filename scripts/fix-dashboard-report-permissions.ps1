$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$ComposeArgs = @("-f", "docker-compose.yml", "-f", "docker-compose.dashboard.yml")

Write-Host "Fixing permissions on the existing RetailPulse dashboard reports..."
& docker compose @ComposeArgs exec -T airflow-scheduler sh -lc 'chmod 640 /opt/airflow/project/data/reports/latest.json /opt/airflow/project/data/reports/latest_daily_sales.csv && ls -ln /opt/airflow/project/data/reports/latest.json /opt/airflow/project/data/reports/latest_daily_sales.csv'
if ($LASTEXITCODE -ne 0) {
    throw "Could not update report permissions. Confirm airflow-scheduler is running and the report files exist."
}

Write-Host "Checking that the non-root dashboard user can read both files..."
& docker compose @ComposeArgs exec -T dashboard sh -lc 'test -r /app/data/reports/latest.json && test -r /app/data/reports/latest_daily_sales.csv && echo "Dashboard can read both report files."'
if ($LASTEXITCODE -ne 0) {
    throw "The dashboard still cannot read the reports. Run the diagnostic command and share its output."
}

Write-Host "Report permissions fixed. Refresh http://localhost:8501."
