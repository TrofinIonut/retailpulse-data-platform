# Airflow's official image and Python constraints are pinned together.
FROM apache/airflow:3.4.0-python3.12

ARG AIRFLOW_VERSION=3.4.0
ARG PYTHON_VERSION=3.12

# Install the Postgres driver using the exact constraints published for this
# Airflow release. Keep this environment separate from dbt's dependencies.
USER airflow
RUN pip install --no-cache-dir "psycopg2-binary==2.9.13" \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt"

# dbt has its own venv so upgrading dbt dependencies cannot silently alter
# Airflow's dependency set.
USER root
# Ensure the named Docker volume mounted at AIRFLOW_HOME inherits writable ownership.
RUN mkdir -p /opt/airflow/airflow-home \
    && chown airflow:root /opt/airflow/airflow-home \
    && python -m venv /opt/dbt_venv \
    && /opt/dbt_venv/bin/pip install --no-cache-dir \
        "dbt-core==1.11.17" \
        "dbt-postgres==1.11.0" \
    && chown -R airflow:root /opt/dbt_venv

USER airflow
