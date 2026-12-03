#!/usr/bin/env bash
set -euo pipefail

# Keep Airflow metadata and analytics data in separate databases on the same
# local PostgreSQL service. current_user is escaped as an SQL identifier.
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<-EOSQL
SELECT format('CREATE DATABASE retail_analytics OWNER %I', current_user)
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'retail_analytics')
\gexec
EOSQL
