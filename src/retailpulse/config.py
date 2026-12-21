"""Runtime configuration and Postgres connection helpers."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass


@dataclass(frozen=True)
class WarehouseConfig:
    host: str
    port: int
    database: str
    user: str
    password: str


def warehouse_config() -> WarehouseConfig:
    required = ("WAREHOUSE_HOST", "WAREHOUSE_DB", "WAREHOUSE_USER", "WAREHOUSE_PASSWORD")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing warehouse environment variables: " + ", ".join(missing))
    return WarehouseConfig(
        host=os.environ["WAREHOUSE_HOST"],
        port=int(os.environ.get("WAREHOUSE_PORT", "5432")),
        database=os.environ["WAREHOUSE_DB"],
        user=os.environ["WAREHOUSE_USER"],
        password=os.environ["WAREHOUSE_PASSWORD"],
    )


@contextmanager
def warehouse_connection() -> Iterator[object]:
    """Yield a psycopg2 connection and always close its socket on exit."""
    import psycopg2

    cfg = warehouse_config()
    conn = psycopg2.connect(
        host=cfg.host,
        port=cfg.port,
        dbname=cfg.database,
        user=cfg.user,
        password=cfg.password,
        connect_timeout=10,
        application_name="retailpulse",
    )
    try:
        with conn:
            yield conn
    finally:
        conn.close()
