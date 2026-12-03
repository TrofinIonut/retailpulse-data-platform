"""RetailPulse daily synthetic-source -> Postgres -> dbt -> KPI report DAG."""

from __future__ import annotations

import os
import subprocess
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.sdk import dag, get_current_context, task

PROJECT_DIR = Path(os.environ.get("RETAILPULSE_PROJECT_DIR", "/opt/airflow/project"))
DBT_DIR = Path(os.environ.get("DBT_PROJECT_DIR", str(PROJECT_DIR / "dbt")))
DBT_BIN = "/opt/dbt_venv/bin/dbt"


def _warehouse_connection():
    import psycopg2

    return psycopg2.connect(
        host=os.environ["WAREHOUSE_HOST"],
        port=int(os.environ.get("WAREHOUSE_PORT", "5432")),
        dbname=os.environ["WAREHOUSE_DB"],
        user=os.environ["WAREHOUSE_USER"],
        password=os.environ["WAREHOUSE_PASSWORD"],
        connect_timeout=10,
        application_name="retailpulse-airflow",
    )


@dag(
    dag_id="retail_analytics_pipeline",
    description="Generate, validate, ingest, transform, test and report retail analytics data.",
    schedule="@daily",
    start_date=pendulum.datetime(2025, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args={"owner": "retailpulse", "retries": 2, "retry_delay": timedelta(minutes=2)},
    tags=["portfolio", "data-engineering", "postgres", "dbt"],
    is_paused_upon_creation=True,
)
def retail_analytics_pipeline():
    @task
    def ensure_raw_schema() -> None:
        from retailpulse.ingestion import ensure_raw_schema

        ensure_raw_schema()

    @task
    def generate_source_batch() -> dict:
        from retailpulse.generator import generate_batch

        context = get_current_context()
        from retailpulse.run_dates import resolve_batch_date

        # Airflow 3 can create manual DagRuns without a logical_date. In that
        # case use the run's stable run_after timestamp so retries of the same
        # DagRun keep the same deterministic batch identity.
        logical_date = resolve_batch_date(context)
        project_dir = Path(os.environ.get("RETAILPULSE_PROJECT_DIR", "/opt/airflow/project"))
        output_root = project_dir / "data" / "generated"

        # First run creates a 30-day history with 5,000 orders. Subsequent
        # scheduled runs create one new daily batch with 200 orders.
        bootstrap_id = f"bootstrap_{logical_date:%Y%m%d}"
        daily_id = f"daily_{logical_date:%Y%m%d}"
        with closing(_warehouse_connection()) as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT batch_id FROM raw.batch_history WHERE batch_id IN (%s, %s)",
                    (bootstrap_id, daily_id),
                )
                existing_batches = {row[0] for row in cursor.fetchall()}
                cursor.execute("SELECT EXISTS (SELECT 1 FROM raw.batch_history)")
                has_history = bool(cursor.fetchone()[0])

        # Preserve the same batch identity when an operator clears and reruns
        # an already-loaded DagRun. Otherwise choose bootstrap or daily based
        # on whether this warehouse already contains an earlier batch.
        if bootstrap_id in existing_batches:
            batch_id, days, order_count = bootstrap_id, 30, 5000
        elif daily_id in existing_batches:
            batch_id, days, order_count = daily_id, 1, 200
        elif has_history:
            batch_id, days, order_count = daily_id, 1, 200
        else:
            batch_id, days, order_count = bootstrap_id, 30, 5000

        folder = generate_batch(
            batch_date=logical_date,
            batch_id=batch_id,
            output_root=output_root,
            days=days,
            order_count=order_count,
        )
        return {"batch_id": batch_id, "batch_dir": str(folder), "logical_date": logical_date.isoformat()}

    @task
    def validate_source_batch(batch: dict) -> dict:
        from retailpulse.validation import validate_batch

        result = validate_batch(Path(batch["batch_dir"]))
        return {
            **batch,
            "manifest_sha256": result.manifest_sha256,
            "row_counts": result.row_counts,
            "dataset_start": result.dataset_start.isoformat(),
            "dataset_end": result.dataset_end.isoformat(),
        }

    @task
    def load_raw_batch(batch: dict) -> dict:
        from retailpulse.ingestion import ingest_batch

        result = ingest_batch(
            batch_dir=Path(batch["batch_dir"]),
            batch_id=batch["batch_id"],
            manifest_sha256=batch["manifest_sha256"],
            dataset_start=batch["dataset_start"],
            dataset_end=batch["dataset_end"],
            expected_rows=batch["row_counts"],
        )
        return {**batch, "ingestion": result}

    @task
    def dbt_build(batch: dict) -> dict:
        command = [
            DBT_BIN,
            "build",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--target",
            "local",
        ]
        environment = os.environ.copy()
        environment["DBT_LOG_FORMAT"] = "json"
        subprocess.run(command, cwd=DBT_DIR, env=environment, check=True, timeout=1800)
        return batch

    @task
    def publish_kpi_report(batch: dict) -> dict:
        from retailpulse.reporting import publish_kpi_report

        report_path = publish_kpi_report(
            batch_id=batch["batch_id"],
            dataset_start=batch["dataset_start"],
            dataset_end=batch["dataset_end"],
            output_dir=PROJECT_DIR / "data" / "reports",
        )
        return {"batch_id": batch["batch_id"], "report_path": str(report_path)}

    ready = ensure_raw_schema()
    generated = generate_source_batch()
    ready >> generated
    checked = validate_source_batch(generated)
    loaded = load_raw_batch(checked)
    transformed = dbt_build(loaded)
    publish_kpi_report(transformed)


retail_analytics_pipeline()
