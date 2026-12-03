"""Publish complete JSON and CSV reports from dbt marts."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from retailpulse.config import warehouse_connection


def _json_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # mkstemp creates files as 0600 by default. Airflow writes with GID 0,
        # while the dashboard runs as an unprivileged user in GID 0. Make the
        # completed report group-readable before atomically publishing it.
        os.chmod(temporary_name, 0o640)
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except FileNotFoundError:
            pass
        raise


def publish_kpi_report(batch_id: str, dataset_start: str, dataset_end: str, output_dir: Path) -> Path:
    """Publish a complete daily sales history and all-time portfolio summary.

    The daily mart is exported without a row limit. The previous 200-row cap
    truncated the 30-day bootstrap to only the most recent few dates, which
    made trend analysis incomplete even though the warehouse held the full
    history.
    """
    with warehouse_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT COALESCE(SUM(net_revenue), 0), COALESCE(SUM(gross_profit), 0),
                       COALESCE(SUM(total_orders), 0), COALESCE(SUM(paid_orders), 0),
                       COALESCE(SUM(units_sold), 0), COALESCE(SUM(refunded_orders), 0),
                       COALESCE(SUM(cancelled_orders), 0), MIN(order_date), MAX(order_date)
                FROM marts.mart_daily_sales
            """)
            totals = cursor.fetchone()

            cursor.execute("""
                SELECT order_date, region, channel, total_orders, paid_orders,
                       refunded_orders, cancelled_orders, units_sold, gross_revenue,
                       discount_amount, net_revenue, cost_of_goods_sold, gross_profit,
                       average_order_value
                FROM marts.mart_daily_sales
                ORDER BY order_date DESC, region, channel
            """)
            daily_columns = [desc[0] for desc in cursor.description]
            daily_rows = [dict(zip(daily_columns, row)) for row in cursor.fetchall()]

            cursor.execute("""
                SELECT product_id, product_name, category, units_sold, net_revenue,
                       gross_profit, revenue_share
                FROM marts.mart_product_performance
                ORDER BY net_revenue DESC
                LIMIT 10
            """)
            product_columns = [desc[0] for desc in cursor.description]
            top_products = [dict(zip(product_columns, row)) for row in cursor.fetchall()]

            cursor.execute("""
                SELECT
                    customer_segment,
                    count(*)::bigint AS customers,
                    sum(total_orders)::bigint AS total_orders,
                    sum(net_revenue)::numeric(16,2) AS net_revenue,
                    avg(net_revenue)::numeric(16,2) AS average_lifetime_value,
                    avg(case when is_repeat_customer then 1.0 else 0.0 end)::numeric(8,4) AS repeat_customer_rate
                FROM marts.mart_customer_lifetime_value
                GROUP BY customer_segment
                ORDER BY sum(net_revenue) DESC
            """)
            segment_columns = [desc[0] for desc in cursor.description]
            segments = [dict(zip(segment_columns, row)) for row in cursor.fetchall()]

    report = {
        "project": "RetailPulse",
        "report_version": 2,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "batch_id": batch_id,
        "dataset_range": {
            "start": _json_value(totals[7]) or dataset_start,
            "end": _json_value(totals[8]) or dataset_end,
        },
        "all_time_summary": {
            "net_revenue_eur": _json_value(totals[0]),
            "gross_profit_eur": _json_value(totals[1]),
            "orders": int(totals[2]),
            "paid_orders": int(totals[3]),
            "units_sold": int(totals[4]),
            "refunded_orders": int(totals[5]),
            "cancelled_orders": int(totals[6]),
        },
        "daily_sales": [{key: _json_value(value) for key, value in row.items()} for row in daily_rows],
        "top_products": [{key: _json_value(value) for key, value in row.items()} for row in top_products],
        "customer_segments": [{key: _json_value(value) for key, value in row.items()} for row in segments],
    }

    output_dir = Path(output_dir)
    date_path = output_dir / f"{dataset_end}.json"
    json_text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    _atomic_write_text(date_path, json_text)
    _atomic_write_text(output_dir / "latest.json", json_text)

    # Export every daily/region/channel aggregate so the dashboard has the
    # complete date range represented in the warehouse marts.
    if daily_rows:
        from io import StringIO

        buffer = StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=daily_columns)
        writer.writeheader()
        writer.writerows(daily_rows)
        _atomic_write_text(output_dir / "latest_daily_sales.csv", buffer.getvalue())
    return date_path
