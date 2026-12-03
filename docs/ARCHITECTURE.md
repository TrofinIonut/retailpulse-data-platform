# Architecture

RetailPulse is a local batch analytics platform. Docker Compose provides the runtime, Airflow coordinates the workflow, PostgreSQL stores the raw and analytical data, dbt transforms and tests it, and a separate Streamlit service presents the published report bundle.

![RetailPulse architecture](assets/architecture.svg)

## Runtime components

| Component | Responsibility |
|---|---|
| Docker Compose | Starts PostgreSQL, Airflow services and the separate dashboard service |
| Apache Airflow 3.4.0 | API server, scheduler, DAG processor and triggerer; the DAG uses `LocalExecutor` |
| Python source package | Generates deterministic CSV batches, validates the manifest/data contracts, ingests records and publishes reports |
| PostgreSQL 18 | Holds the Airflow metadata database and the `retail_analytics` warehouse database |
| dbt Core 1.11.17 + dbt-postgres 1.11.0 | Builds staging, intermediate, incremental fact, dimensions and marts; executes tests |
| Streamlit + Plotly | Reads the report bundle and renders business-facing views; no direct warehouse connection |

The Airflow metadata database and analytics warehouse are separate databases on the same local PostgreSQL service. dbt runs in a dedicated Python virtual environment inside the Airflow image to isolate its dependencies from Airflow's constraints.

## Data flow

1. Airflow ensures the `raw` schema exists.
2. The source generator creates a 30-day bootstrap batch on the first successful load. Later scheduled runs create one-day batches.
3. Validation checks the manifest, SHA-256 checksums, byte sizes, exact CSV headers, expected row counts, unique identifiers, foreign keys, allowed enums, numeric ranges and payment/order reconciliation.
4. The ingestion layer copies CSV rows into temporary PostgreSQL staging tables with `COPY`, merges customer/product reference data, inserts transaction rows and writes batch history in one transaction.
5. `dbt build` creates normalized staging models, enriched order-line calculations, an incremental order fact, dimensions and marts. The incremental fact reprocesses a three-day lookback window.
6. The report publisher queries the marts and atomically writes a dated JSON report, `latest.json` and `latest_daily_sales.csv`.
7. The dashboard reads only the two published files from a read-only volume. It does not need a database URL or warehouse credentials.

## Data layers and grains

- **Raw:** validated input entities and batch history.
- **Staging:** typed, standardized views over raw sources.
- **Intermediate:** enriched order-line calculations.
- **Marts:** order fact, customer/product dimensions and business aggregates.

Key model grains:

| Model | Grain |
|---|---|
| `fct_orders` | One row per order |
| `dim_customers` | One row per customer |
| `dim_products` | One row per product |
| `mart_daily_sales` | Order date × region × channel |
| `mart_product_performance` | One row per product |
| `mart_customer_lifetime_value` | One row per customer |

## Reliability and quality controls

- Deterministic batch identity is derived from the Airflow logical date and batch type.
- `manifest.json` records file hashes and counts; validation checks the manifest before ingestion.
- The ingestion transaction ensures partial loads are rolled back on failure.
- A matching completed batch ID and manifest hash can be safely retried as a no-op; an altered manifest for the same batch ID is rejected.
- Airflow has bounded retries and one active DAG run to avoid concurrent demo writes.
- dbt schema/relationship tests and custom SQL assertions check the transformed data; Python tests cover generation and source validation.
- JSON/CSV reports use temporary files and atomic replacement so the dashboard does not read a partially written report.

## Local-only boundary

The Compose configuration binds host ports to loopback and is intended for local development and portfolio demonstrations. It is not a production deployment template. A production system would need production authentication, managed secrets, backups, network policy, monitoring/alerting, retention controls, workload isolation and a deployment strategy appropriate to the workload.
