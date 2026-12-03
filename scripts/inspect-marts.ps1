$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host 'Daily sales (most recent 14 rows)' -ForegroundColor Cyan
docker compose exec -T warehouse psql -U retailpulse -d retail_analytics -c "SELECT order_date, region, channel, total_orders, paid_orders, net_revenue, gross_profit FROM marts.mart_daily_sales ORDER BY order_date DESC, net_revenue DESC LIMIT 14;"
if ($LASTEXITCODE -ne 0) { throw 'Could not query mart_daily_sales. Has the pipeline completed successfully?' }

Write-Host "`nTop products" -ForegroundColor Cyan
docker compose exec -T warehouse psql -U retailpulse -d retail_analytics -c "SELECT product_name, category, units_sold, net_revenue, gross_profit FROM marts.mart_product_performance ORDER BY net_revenue DESC LIMIT 10;"
