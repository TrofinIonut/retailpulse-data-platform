# RetailPulse â€” End-to-End Retail Analytics Data Platform

A reproducible, locally runnable batch data platform that generates synthetic retail data, validates source contracts, loads PostgreSQL, orchestrates transformations with Apache Airflow and dbt, and serves business-facing analytics through a Streamlit dashboard.

<p align="left">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="Apache Airflow 3.4" src="https://img.shields.io/badge/Apache%20Airflow-3.4-017CEE?logo=apacheairflow&logoColor=white">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white">
  <img alt="dbt Core 1.11" src="https://img.shields.io/badge/dbt-Core%201.11-FF694B?logo=dbt&logoColor=white">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white">
  <img alt="Streamlit" src="https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white">
</p>

> **Portfolio scope:** this is a local engineering demonstration, not a production deployment. Every customer, order, payment and product record is synthetic; it contains no real customer information.

## Dashboard preview

The dashboard provides an overview of revenue, profit, order activity and units sold, then lets the user explore sales by date, region and channel, product performance, customer segments and data health.

![RetailPulse Analytics dashboard overview](docs/assets/dashboard-overview.webp)

*Local dashboard screenshot from the synthetic 30-day bootstrap run, 3 December 2026.*

## What it demonstrates

| Area | Implementation |
|---|---|
| Batch generation | Deterministic Python source generator; first run creates 30 days of history, later runs create one-day batches |
| Data contracts | Manifest checksums, exact headers, row counts, identifier uniqueness, foreign keys, enum/range checks and financial reconciliation |
| Warehouse ingestion | PostgreSQL `COPY` into temporary staging tables, followed by transactional upserts/inserts |
| Orchestration | Apache Airflow 3 DAG with retries, a daily schedule and one active run |
| Transformations | dbt staging, intermediate calculations, incremental order fact, dimensions and analytical marts |
| Data quality | dbt schema/relationship tests plus custom SQL assertions and Python unit tests |
| Reporting | Atomic JSON and CSV report publication from dbt marts |
| Analytics UI | Streamlit + Plotly dashboard that reads the report bundle from a read-only mount |
| Reproducibility | Docker Compose, PowerShell operations scripts and GitHub Actions validation |

## Architecture

![RetailPulse architecture diagram](docs/assets/architecture.svg)

See [Architecture](docs/ARCHITECTURE.md) for runtime components and the detailed flow, [Engineering decisions](docs/ENGINEERING_DECISIONS.md) for key trade-offs, and [Data dictionary](docs/DATA_DICTIONARY.md) for source and model definitions.

## End-to-end pipeline

The Airflow DAG, `retail_analytics_pipeline`, coordinates six stages:

1. **Prepare the raw layer.** Ensure the PostgreSQL `raw` schema and required tables exist.
2. **Generate a source batch.** The first run creates a 30-day bootstrap dataset with 5,000 orders, 1,000 customers and 60 products. Later daily runs generate a one-day batch with 200 new orders.
3. **Validate the batch.** Verify the manifest, SHA-256 hashes, file sizes, CSV headers, row counts, unique identifiers, foreign keys, allowed values, numeric ranges and payment/order total reconciliation.
4. **Load PostgreSQL.** Use `COPY` into temporary tables, merge customer/product reference data, insert transaction data and write batch history in a database transaction.
5. **Build and test dbt models.** Normalize source data, enrich order lines, incrementally build the order fact, create dimensions/marts and execute data-quality tests.
6. **Publish analytics.** Write a dated JSON report, `latest.json` and `latest_daily_sales.csv` using temporary files and atomic replacement.

The first bootstrap batch is keyed to the Airflow logical date. Rerunning the same date reuses its batch identity, allowing the ingestion layer to treat an already-loaded identical batch as a no-op rather than silently loading duplicate transactions.

## Data model

The warehouse separates source data from business-facing models:

| Layer | Representative models | Purpose |
|---|---|---|
| `raw` | customers, products, orders, order_items, payments, batch history | Validated source records and ingestion metadata |
| `staging` | `stg_customers`, `stg_products`, `stg_orders`, `stg_order_items`, `stg_payments` | Typed, normalized source views |
| `intermediate` | `int_order_items_enriched` | Line-level gross value, discount, net merchandise value and cost |
| `marts` | `fct_orders`, `dim_customers`, `dim_products` | Reusable order fact and conformed dimensions |
| `marts` | `mart_daily_sales`, `mart_product_performance`, `mart_customer_lifetime_value` | Date/region/channel, product and customer analytics |

Important grains are one row per order in `fct_orders`, one row per date Ã— region Ã— channel in `mart_daily_sales`, one row per product in `mart_product_performance`, and one row per customer in `mart_customer_lifetime_value`.

## Sample run: analytical snapshot

The following figures are from the project's synthetic 30-day bootstrap dataset covering **4 Novemberâ€“3 December 2026**. They demonstrate the outputs and metric definitions; they are not real retail performance.

| KPI | Sample result |
|---|---:|
| Net revenue | **â‚¬1,495,401.03** |
| Gross profit | **â‚¬604,372.69** |
| Gross margin | **40.4%** |
| Orders | **5,000** |
| Paid orders | **3,870** (77.4% of orders) |
| Units sold | **8,884** |
| Refunded orders | **425** |
| Cancelled orders | **503** |
| Date Ã— region Ã— channel aggregate rows | **1,174** |

A few observations from the same generated report:

- The consumer segment contributes approximately **74.6%** of net revenue in this sample; business contributes 16.5% and student 8.9%.
- The ten highest-revenue products contribute approximately **31.1%** of net revenue. The top product accounts for about 4.3%, so no single item dominates the total in this generated sample.
- The student segment has the highest observed repeat-customer rate in this sample (97.8%), compared with 95.0% for consumer and 95.2% for business. Segment sizes differ, and these generated values should not be generalized to real customers.

More definitions, calculations and caveats are documented in [Analytical findings](docs/ANALYTICAL_FINDINGS.md). In particular, refunded and cancelled counts are separate status indicators and must not be added together as though they were mutually exclusive.

## Quick start â€” Windows PowerShell

### Prerequisites

- Windows 11 with Docker Desktop using the WSL 2 / Linux containers backend (or Docker Engine on Linux/macOS).
- Docker Compose v2 (`docker compose`).
- PowerShell 5.1 or PowerShell 7.
- Approximately 6â€“8 GB of memory available to Docker and enough disk for the images and volumes.

### 1. Start the data platform

Open PowerShell in the repository root:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

On first start, the script creates a local `.env` file containing generated secrets. The file is Git-ignored and should never be committed.

Retrieve the generated Airflow login password:

```powershell
docker compose exec airflow-api-server cat /opt/airflow/airflow-home/simple_auth_manager_passwords.json.generated
```

Open [http://localhost:8080](http://localhost:8080) and sign in with username `admin` and the generated password.

### 2. Trigger the pipeline

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-pipeline.ps1
```

Follow the `retail_analytics_pipeline` DAG in the Airflow UI until all tasks succeed. The initial run creates the 30-day sample history; later scheduled runs append one-day batches.

### 3. Validate and start the dashboard

After a successful run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\validate-dashboard-report.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\start-dashboard.ps1
```

Open [http://localhost:8501](http://localhost:8501). The dashboard is a separate Compose service and reads `data/reports/latest.json` and `data/reports/latest_daily_sales.csv` through a read-only mount; it does not connect directly to PostgreSQL.

For details on dashboard tabs, report semantics and logs, see [Dashboard guide](docs/DASHBOARD.md).

## Local testing and CI

Run the Python unit tests without Docker or PostgreSQL:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
python -m compileall -q src dashboard scripts airflow tests
python scripts/validate_project.py
```

`requirements-dev.txt` installs the pinned pytest, PyYAML and Ruff tools. If pytest's default temporary-directory cleanup fails on Windows, use a repository-local directory with `python -m pytest -q --basetemp=.pytest-run`.

GitHub Actions runs the unit suite, Ruff, Python compilation and Compose/dbt configuration validation on pushes and pull requests. The containerized Airflow run additionally exercises the PostgreSQL ingestion and dbt integration path.

## Useful operations

| Goal | Command |
|---|---|
| Start / build Airflow and PostgreSQL | `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1` |
| Trigger a DAG run | `powershell -ExecutionPolicy Bypass -File .\scripts\run-pipeline.ps1` |
| Show Airflow password | `docker compose exec airflow-api-server cat /opt/airflow/airflow-home/simple_auth_manager_passwords.json.generated` |
| Inspect container status | `powershell -ExecutionPolicy Bypass -File .\scripts\status.ps1` |
| Follow scheduler logs | `docker compose logs -f airflow-scheduler` |
| Follow dashboard logs | `docker compose -f docker-compose.yml -f docker-compose.dashboard.yml logs -f dashboard` |
| Stop the dashboard only | `powershell -ExecutionPolicy Bypass -File .\scripts\stop-dashboard.ps1` |
| Stop Airflow/PostgreSQL, keep data | `powershell -ExecutionPolicy Bypass -File .\scripts\stop.ps1` |
| Reset local volumes and generated data | `powershell -ExecutionPolicy Bypass -File .\scripts\reset.ps1` |

`reset.ps1` is destructive to local Docker volumes and generated batches/reports; it asks for confirmation. The `.env` file is preserved.

## Repository map

```text
retailpulse-data-platform/
â”œâ”€â”€ airflow/dags/                 # Airflow orchestration
â”œâ”€â”€ dashboard/                    # Streamlit + Plotly application
â”œâ”€â”€ dbt/
â”‚   â”œâ”€â”€ models/                    # Staging, intermediate, facts, dimensions and marts
â”‚   â””â”€â”€ tests/                     # Custom SQL quality assertions
â”œâ”€â”€ docs/                          # Architecture, data dictionary, SQL and dashboard guides
â”‚   â”œâ”€â”€ assets/                    # Architecture diagram and dashboard screenshot
â”‚   â”œâ”€â”€ ANALYTICAL_FINDINGS.md
â”‚   â””â”€â”€ ENGINEERING_DECISIONS.md
â”œâ”€â”€ scripts/                       # PowerShell operations and validation
â”œâ”€â”€ src/retailpulse/               # Generator, validation, ingestion and reporting code
â”œâ”€â”€ tests/                         # Python unit tests
â”œâ”€â”€ docker-compose.yml
â””â”€â”€ docker-compose.dashboard.yml
```

## Metric semantics and limitations

- Recognized net revenue, cost of goods sold, gross profit and units sold are counted for captured payments in the current marts. Pending, failed, refunded and missing payments contribute zero recognized revenue in this model.
- `total_orders` counts placed orders; `paid_orders` counts captured payments.
- `refunded_orders` is based on payment status; `cancelled_orders` is based on order status. These measures are separate and may overlap.
- Daily AOV is net revenue divided by the number of orders with positive net revenue in the selected date/region/channel slice.
- The dashboard's date/region/channel filters apply to the daily sales aggregate. All-time product and customer-segment summaries remain all-time because those report tables do not carry the same filter dimensions.
- The current model is a portfolio-project definition, not an accounting ledger. Tax, shipping, partial refunds and payment settlement timing are outside scope.
- The synthetic generator is the source connector in this version. Real API ingestion, object storage, CDC/streaming, production authentication, managed secrets, backups, network policy, alerting and production-scale execution are future extensions.

## Security and reproducibility

The local Compose configuration binds service ports to loopback. Keep the environment local; do not expose the Airflow or dashboard services directly to the internet. `.env`, generated batches, reports and runtime artifacts are excluded by `.gitignore`. The dashboard has no warehouse credentials and mounts only the report directory read-only.

## Further documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Engineering decisions](docs/ENGINEERING_DECISIONS.md)
- [Analytical findings](docs/ANALYTICAL_FINDINGS.md)
- [Dashboard guide](docs/DASHBOARD.md)
- [Data dictionary](docs/DATA_DICTIONARY.md)
- [SQL and dbt walkthrough](docs/SQL_WALKTHROUGH.md)

