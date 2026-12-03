$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

function New-RandomHex([int]$ByteCount) {
    $bytes = New-Object byte[] $ByteCount
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}

function New-FernetKey {
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    return [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_')
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker CLI was not found. Install Docker Desktop and enable its WSL 2 Linux-container engine.'
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw 'Docker Engine is not running. Start Docker Desktop, wait until it is ready, and rerun this script.'
}

$needsEnv = -not (Test-Path '.env')
if (-not $needsEnv) {
    $existingEnv = Get-Content '.env' -Raw
    if ($existingEnv -match 'REPLACE_WITH_') { $needsEnv = $true }
}

if ($needsEnv) {
    $envLines = @(
        'POSTGRES_USER=retailpulse',
        "POSTGRES_PASSWORD=$(New-RandomHex 32)",
        'POSTGRES_HOST_PORT=5433',
        'AIRFLOW_HOST_PORT=8080',
        'AIRFLOW_UID=50000',
        "AIRFLOW_FERNET_KEY=$(New-FernetKey)",
        "AIRFLOW_API_SECRET_KEY=$(New-RandomHex 32)"
    )
    [System.IO.File]::WriteAllLines((Join-Path $ProjectRoot '.env'), $envLines, [System.Text.UTF8Encoding]::new($false))
    Write-Host 'Created .env with unique local database and Airflow secrets.' -ForegroundColor Green
}

Write-Host 'Validating Docker Compose configuration...' -ForegroundColor Cyan
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose configuration validation failed.' }

Write-Host 'Building and starting PostgreSQL and Airflow services...' -ForegroundColor Cyan
docker compose up --build -d airflow-api-server airflow-scheduler airflow-dag-processor airflow-triggerer
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed to start the project. Check `docker compose logs`.' }

$port = 8080
$envFile = Get-Content '.env'
$portLine = $envFile | Where-Object { $_ -match '^AIRFLOW_HOST_PORT=' } | Select-Object -First 1
if ($portLine) { $port = [int]($portLine -split '=', 2)[1] }

Write-Host 'Waiting for the Airflow API server...' -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 36; $i++) {
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:$port/api/v2/monitor/health" -UseBasicParsing -TimeoutSec 4
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { }
    Start-Sleep -Seconds 5
}

if (-not $ready) {
    Write-Warning 'Airflow did not become healthy within three minutes. Inspect: docker compose logs airflow-api-server airflow-init warehouse'
    exit 1
}

Write-Host ''
Write-Host 'RetailPulse is running.' -ForegroundColor Green
Write-Host "Airflow UI: http://localhost:$port"
Write-Host 'Username: admin'
Write-Host 'Get the generated password with:' -ForegroundColor Yellow
Write-Host '  docker compose exec airflow-api-server cat /opt/airflow/airflow-home/simple_auth_manager_passwords.json.generated'
Write-Host ''
Write-Host 'Next, trigger the demo pipeline with:'
Write-Host '  powershell -ExecutionPolicy Bypass -File .\scripts\run-pipeline.ps1'

