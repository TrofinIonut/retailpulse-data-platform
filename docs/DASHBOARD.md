# RetailPulse Analytics Dashboard

RetailPulse includes a local Streamlit + Plotly dashboard that reads the published report files:

- `data/reports/latest.json`
- `data/reports/latest_daily_sales.csv`

The dashboard is a separate Docker Compose service. It does not connect directly to PostgreSQL, does not need warehouse credentials, and mounts the report directory read-only.

## 1. Refresh the report bundle

The dashboard patch updates `src/retailpulse/reporting.py` to publish the complete daily sales mart instead of limiting the export to 200 rows. It also adds refunded/cancelled order totals and increments the report schema to version 2.

After extracting the patch, run the Airflow pipeline again:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-pipeline.ps1
```

The already loaded bootstrap batch is idempotent. The DAG reuses the same batch identity, validates/loads safely, rebuilds dbt models and republishes the report. The output should now cover the dataset range in `latest.json` (for the bootstrap batch, 2026-11-04 through 2026-12-03) rather than only the latest 200 regional/channel aggregates.

Validate the refreshed export:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\validate-dashboard-report.ps1
```

Expected report version: `2`. JSON and CSV daily row counts should match. The detailed CSV should cover the full dataset window.

## 2. Start the dashboard

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-dashboard.ps1
```

Open [http://localhost:8501](http://localhost:8501).

The script builds a dedicated lightweight dashboard image and starts only the dashboard service. It does not rebuild or restart Airflow/PostgreSQL.

Alternatively, run Compose directly:

```powershell
docker compose -f docker-compose.yml -f docker-compose.dashboard.yml up -d --build dashboard
```

## 3. Dashboard sections

- **Overview:** full-mart all-time KPIs, selected-window sales figures, revenue trend, regional performance and channel mix.
- **Sales performance:** date/region/channel-filtered revenue, gross profit, orders, average order value and aggregate detail.
- **Products:** the top 10 products by all-time net revenue, with category mix and gross margin.
- **Customers:** all-time customer segments, lifetime value and repeat-customer rates.
- **Data health:** report version, data coverage, duplicate key check, customer revenue reconciliation and report downloads.

The sidebar filters apply to daily sales aggregates. The all-time summary cards, top product list and customer-segment metrics are intentionally not changed by those filters because the published report does not include date/region/channel dimensions for those tables.

## 4. Data definitions and limits

- All records are synthetic portfolio data and do not describe real customers or transactions.
- Net revenue and gross profit are sourced from the dbt marts. The marts use captured payments for recognized financial amounts.
- `total_orders` includes all order states represented in the mart; `paid_orders` counts captured payments.
- `refunded_orders` and `cancelled_orders` are separately reported indicators. They should not be assumed to be mutually exclusive.
- Average order value is calculated from net revenue divided by paid orders for the selected slice.
- The product report is deliberately limited to the top 10 products; the dashboard labels it accordingly.
- The dashboard reads the JSON and CSV report bundle, not live SQL tables. The report is refreshed by the Airflow DAG. Press **Refresh data** in the dashboard after a new successful pipeline run; its cache also expires automatically.

## 5. Logs and shutdown

```powershell
docker compose -f docker-compose.yml -f docker-compose.dashboard.yml logs -f dashboard
```

Stop only the dashboard:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\stop-dashboard.ps1
```

Airflow, PostgreSQL, their named volumes, the `.env` file and reports remain untouched.

## 6. Network exposure

Compose binds the dashboard to `127.0.0.1` on the host. It is intended for local development and portfolio demonstrations, not public internet exposure. Do not remove the loopback binding without adding appropriate authentication and network controls.
