$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host 'WARNING: this permanently deletes the local PostgreSQL databases, Airflow metadata/password volume, and generated reports.' -ForegroundColor Yellow
$confirmation = Read-Host 'Type RESET RETAILPULSE to continue'
if ($confirmation -cne 'RESET RETAILPULSE') {
    Write-Host 'Reset cancelled.'
    exit 0
}

docker compose down --volumes --remove-orphans
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not remove project volumes.' }
foreach ($path in @('data/generated', 'data/reports', 'data/quarantine', 'dbt/target', 'dbt/logs', 'dbt/dbt_packages')) {
    if (Test-Path $path) { Get-ChildItem -LiteralPath $path -Force | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue }
}
Write-Host 'Local project data reset. The .env secrets file was preserved.' -ForegroundColor Green
Write-Host 'Run scripts/start.ps1 to initialize a fresh environment.'
