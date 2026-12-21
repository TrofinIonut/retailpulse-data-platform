"""Validate key project configuration files without requiring Docker."""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    compose_path = ROOT / "docker-compose.yml"
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    required_services = {
        "warehouse", "airflow-init", "airflow-api-server",
        "airflow-scheduler", "airflow-dag-processor", "airflow-triggerer",
    }
    services = set(compose.get("services", {}))
    missing = required_services - services
    if missing:
        raise SystemExit(f"docker-compose.yml missing services: {sorted(missing)}")
    if compose["services"]["warehouse"]["image"] != "postgres:18-alpine":
        raise SystemExit("Unexpected PostgreSQL image pin")
    if compose["services"]["airflow-api-server"]["ports"][0].split(":")[0] != "127.0.0.1":
        raise SystemExit("Airflow UI must remain bound to loopback")
    if "/var/lib/postgresql" not in compose["services"]["warehouse"]["volumes"][0]:
        raise SystemExit("PostgreSQL 18 volume must be mounted at /var/lib/postgresql")
    if compose["services"]["airflow-api-server"].get("healthcheck") is None:
        raise SystemExit("Airflow API server must have a health check")

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    if "apache/airflow:3.4.0-python3.12" not in dockerfile or "/opt/dbt_venv/bin/pip" not in dockerfile:
        raise SystemExit("Dockerfile must pin Airflow and install dbt in its isolated venv")
    if "mkdir -p /opt/airflow/airflow-home" not in dockerfile or "chown airflow:root /opt/airflow/airflow-home" not in dockerfile:
        raise SystemExit("Dockerfile must prepare the persistent Airflow home volume with writable ownership")

    dbt_project = yaml.safe_load((ROOT / "dbt" / "dbt_project.yml").read_text(encoding="utf-8"))
    if dbt_project.get("name") != "retailpulse":
        raise SystemExit("dbt project name must be retailpulse")

    profiles = yaml.safe_load((ROOT / "dbt" / "profiles.yml").read_text(encoding="utf-8"))
    if profiles.get("retailpulse", {}).get("outputs", {}).get("local", {}).get("type") != "postgres":
        raise SystemExit("dbt local profile must use Postgres")

    for path in (ROOT / "dbt").rglob("*.yml"):
        yaml.safe_load(path.read_text(encoding="utf-8"))

    dag_source = (ROOT / "airflow" / "dags" / "retail_analytics_pipeline.py").read_text(encoding="utf-8")
    if "ready >> generated" not in dag_source:
        raise SystemExit("Airflow DAG must ensure raw schema before batch generation")
    if "bootstrap_id in existing_batches" not in dag_source or "daily_id in existing_batches" not in dag_source:
        raise SystemExit("Airflow DAG must preserve batch identity on same-date retries")

    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for ignored_path in (".env", "data/generated/", "data/reports/", "dbt/target/"):
        if ignored_path not in gitignore:
            raise SystemExit(f".gitignore must exclude generated or secret path: {ignored_path}")

    print("RetailPulse configuration validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
