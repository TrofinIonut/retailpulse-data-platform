"""Transactional Postgres raw-layer setup and COPY-based ingestion."""

from __future__ import annotations

import json
from pathlib import Path

from retailpulse.config import warehouse_connection
from retailpulse.validation import validate_batch

RAW_DDL = """
CREATE SCHEMA IF NOT EXISTS raw;

CREATE TABLE IF NOT EXISTS raw.batch_history (
    batch_id text PRIMARY KEY,
    dataset_start date NOT NULL,
    dataset_end date NOT NULL,
    manifest_sha256 text NOT NULL,
    row_counts jsonb NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.customers (
    customer_id text PRIMARY KEY,
    first_name text NOT NULL,
    last_name text NOT NULL,
    email text NOT NULL,
    city text NOT NULL,
    region text NOT NULL,
    country text NOT NULL,
    customer_segment text NOT NULL,
    signup_date date NOT NULL,
    source_batch_id text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.products (
    product_id text PRIMARY KEY,
    product_name text NOT NULL,
    category text NOT NULL,
    unit_cost numeric(12,2) NOT NULL CHECK (unit_cost >= 0),
    list_price numeric(12,2) NOT NULL CHECK (list_price > 0),
    source_batch_id text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.orders (
    order_id text PRIMARY KEY,
    customer_id text NOT NULL REFERENCES raw.customers(customer_id),
    order_ts timestamptz NOT NULL,
    status text NOT NULL,
    channel text NOT NULL,
    currency char(3) NOT NULL,
    source_batch_id text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.order_items (
    order_item_id text PRIMARY KEY,
    order_id text NOT NULL REFERENCES raw.orders(order_id),
    product_id text NOT NULL REFERENCES raw.products(product_id),
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12,2) NOT NULL CHECK (unit_price > 0),
    discount_pct numeric(5,2) NOT NULL CHECK (discount_pct BETWEEN 0 AND 0.80),
    source_batch_id text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS raw.payments (
    payment_id text PRIMARY KEY,
    order_id text NOT NULL UNIQUE REFERENCES raw.orders(order_id),
    payment_ts timestamptz NOT NULL,
    payment_method text NOT NULL,
    amount numeric(12,2) NOT NULL CHECK (amount > 0),
    payment_status text NOT NULL,
    source_batch_id text NOT NULL,
    loaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_raw_orders_order_ts ON raw.orders(order_ts);
CREATE INDEX IF NOT EXISTS idx_raw_orders_customer_id ON raw.orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_raw_items_order_id ON raw.order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_raw_items_product_id ON raw.order_items(product_id);
CREATE INDEX IF NOT EXISTS idx_raw_payments_order_id ON raw.payments(order_id);
"""

STAGE_DDL = {
    "customers": """CREATE TEMP TABLE stage_customers (
        customer_id text, first_name text, last_name text, email text, city text,
        region text, country text, customer_segment text, signup_date date
    ) ON COMMIT DROP""",
    "products": """CREATE TEMP TABLE stage_products (
        product_id text, product_name text, category text, unit_cost numeric(12,2), list_price numeric(12,2)
    ) ON COMMIT DROP""",
    "orders": """CREATE TEMP TABLE stage_orders (
        order_id text, customer_id text, order_ts timestamptz, status text, channel text, currency char(3)
    ) ON COMMIT DROP""",
    "order_items": """CREATE TEMP TABLE stage_order_items (
        order_item_id text, order_id text, product_id text, quantity integer,
        unit_price numeric(12,2), discount_pct numeric(5,2)
    ) ON COMMIT DROP""",
    "payments": """CREATE TEMP TABLE stage_payments (
        payment_id text, order_id text, payment_ts timestamptz,
        payment_method text, amount numeric(12,2), payment_status text
    ) ON COMMIT DROP""",
}

COPY_COLUMNS = {
    "customers": "customer_id,first_name,last_name,email,city,region,country,customer_segment,signup_date",
    "products": "product_id,product_name,category,unit_cost,list_price",
    "orders": "order_id,customer_id,order_ts,status,channel,currency",
    "order_items": "order_item_id,order_id,product_id,quantity,unit_price,discount_pct",
    "payments": "payment_id,order_id,payment_ts,payment_method,amount,payment_status",
}


def ensure_raw_schema() -> None:
    with warehouse_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(RAW_DDL)


def _copy_file(cursor, table_name: str, path: Path) -> int:
    cursor.execute(STAGE_DDL[table_name])
    sql = f"COPY stage_{table_name} ({COPY_COLUMNS[table_name]}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)"
    with path.open("r", encoding="utf-8", newline="") as handle:
        cursor.copy_expert(sql, handle)
    cursor.execute(f"SELECT COUNT(*) FROM stage_{table_name}")
    return int(cursor.fetchone()[0])


def ingest_batch(
    batch_dir: Path,
    batch_id: str,
    manifest_sha256: str,
    dataset_start: str,
    dataset_end: str,
    expected_rows: dict[str, int],
) -> dict:
    """Validate and load one batch atomically; an already-loaded batch is a no-op."""
    validated = validate_batch(batch_dir)
    if validated.batch_id != batch_id or validated.manifest_sha256 != manifest_sha256:
        raise ValueError("Batch identity or manifest checksum changed after validation")

    loaded_counts = {}
    with warehouse_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(RAW_DDL)
            cursor.execute("SELECT manifest_sha256, row_counts FROM raw.batch_history WHERE batch_id = %s", (batch_id,))
            previous = cursor.fetchone()
            if previous:
                if previous[0] != manifest_sha256:
                    raise ValueError(f"Batch {batch_id} already exists with a different manifest hash")
                return {"batch_id": batch_id, "status": "already_loaded", "row_counts": previous[1]}

            for table_name in ("customers", "products", "orders", "order_items", "payments"):
                loaded_counts[table_name] = _copy_file(cursor, table_name, Path(batch_dir) / f"{table_name}.csv")
                if loaded_counts[table_name] != int(expected_rows[table_name]):
                    raise ValueError(f"COPY row count mismatch for {table_name}")

            cursor.execute("""
                INSERT INTO raw.customers (
                    customer_id, first_name, last_name, email, city, region, country,
                    customer_segment, signup_date, source_batch_id
                )
                SELECT customer_id, first_name, last_name, email, city, region, country,
                       customer_segment, signup_date, %s
                FROM stage_customers
                ON CONFLICT (customer_id) DO UPDATE SET
                    first_name = EXCLUDED.first_name, last_name = EXCLUDED.last_name,
                    email = EXCLUDED.email, city = EXCLUDED.city, region = EXCLUDED.region,
                    country = EXCLUDED.country, customer_segment = EXCLUDED.customer_segment,
                    signup_date = EXCLUDED.signup_date, source_batch_id = EXCLUDED.source_batch_id,
                    loaded_at = now()
            """, (batch_id,))
            cursor.execute("""
                INSERT INTO raw.products (
                    product_id, product_name, category, unit_cost, list_price, source_batch_id
                )
                SELECT product_id, product_name, category, unit_cost, list_price, %s
                FROM stage_products
                ON CONFLICT (product_id) DO UPDATE SET
                    product_name = EXCLUDED.product_name, category = EXCLUDED.category,
                    unit_cost = EXCLUDED.unit_cost, list_price = EXCLUDED.list_price,
                    source_batch_id = EXCLUDED.source_batch_id, loaded_at = now()
            """, (batch_id,))
            cursor.execute("""
                INSERT INTO raw.orders (order_id, customer_id, order_ts, status, channel, currency, source_batch_id)
                SELECT order_id, customer_id, order_ts, status, channel, currency, %s FROM stage_orders
                ON CONFLICT (order_id) DO NOTHING
            """, (batch_id,))
            cursor.execute("""
                INSERT INTO raw.order_items (
                    order_item_id, order_id, product_id, quantity, unit_price, discount_pct, source_batch_id
                )
                SELECT order_item_id, order_id, product_id, quantity, unit_price, discount_pct, %s
                FROM stage_order_items ON CONFLICT (order_item_id) DO NOTHING
            """, (batch_id,))
            cursor.execute("""
                INSERT INTO raw.payments (
                    payment_id, order_id, payment_ts, payment_method, amount, payment_status, source_batch_id
                )
                SELECT payment_id, order_id, payment_ts, payment_method, amount, payment_status, %s
                FROM stage_payments ON CONFLICT (payment_id) DO NOTHING
            """, (batch_id,))
            cursor.execute("""
                INSERT INTO raw.batch_history(batch_id, dataset_start, dataset_end, manifest_sha256, row_counts)
                VALUES (%s, %s, %s, %s, %s::jsonb)
            """, (batch_id, dataset_start, dataset_end, manifest_sha256, json.dumps(loaded_counts)))

    return {"batch_id": batch_id, "status": "loaded", "row_counts": loaded_counts}
