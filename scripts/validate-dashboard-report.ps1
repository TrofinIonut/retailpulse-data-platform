$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$JsonPath = ".\data\reports\latest.json"
$CsvPath = ".\data\reports\latest_daily_sales.csv"

foreach ($Path in @($JsonPath, $CsvPath)) {
    if (-not (Test-Path $Path)) {
        throw "Missing report file: $Path. Run the RetailPulse pipeline first."
    }
}

$Report = Get-Content $JsonPath -Raw | ConvertFrom-Json
$Rows = @(Import-Csv $CsvPath)

if ([int]$Report.report_version -lt 2) {
    throw "Report version $($Report.report_version) is outdated. Run the pipeline again after applying the dashboard patch."
}
if ($Report.daily_sales.Count -ne $Rows.Count) {
    throw "JSON/CSV row mismatch: JSON=$($Report.daily_sales.Count), CSV=$($Rows.Count). Republish the KPI report."
}
if ($Rows.Count -eq 0) {
    throw "The sales CSV contains no rows."
}

$Dates = @($Rows | ForEach-Object { [datetime]::ParseExact($_.order_date, "yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture) })
$MinDate = ($Dates | Measure-Object -Minimum).Minimum
$MaxDate = ($Dates | Measure-Object -Maximum).Maximum
$ExpectedStart = [datetime]::ParseExact($Report.dataset_range.start, "yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture)
$ExpectedEnd = [datetime]::ParseExact($Report.dataset_range.end, "yyyy-MM-dd", [Globalization.CultureInfo]::InvariantCulture)

if ($MinDate.Date -gt $ExpectedStart.Date -or $MaxDate.Date -lt $ExpectedEnd.Date) {
    throw "Sales detail range $($MinDate.ToString('yyyy-MM-dd')) to $($MaxDate.ToString('yyyy-MM-dd')) does not cover dataset range $($Report.dataset_range.start) to $($Report.dataset_range.end)."
}

Write-Host "RetailPulse report bundle validated." -ForegroundColor Green
Write-Host "Report version: $($Report.report_version)"
Write-Host "Daily JSON rows: $($Report.daily_sales.Count)"
Write-Host "Daily CSV rows: $($Rows.Count)"
Write-Host "Date coverage: $($MinDate.ToString('yyyy-MM-dd')) to $($MaxDate.ToString('yyyy-MM-dd'))"
Write-Host "Batch: $($Report.batch_id)"
