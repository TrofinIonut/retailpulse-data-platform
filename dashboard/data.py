"""Load and validate RetailPulse's published JSON/CSV report bundle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

REQUIRED_DAILY_COLUMNS = {
    "order_date",
    "region",
    "channel",
    "total_orders",
    "paid_orders",
    "units_sold",
    "gross_revenue",
    "discount_amount",
    "net_revenue",
    "cost_of_goods_sold",
    "gross_profit",
    "average_order_value",
}
OPTIONAL_DAILY_COLUMNS = {"refunded_orders", "cancelled_orders"}
NUMERIC_DAILY_COLUMNS = [
    "total_orders",
    "paid_orders",
    "units_sold",
    "gross_revenue",
    "discount_amount",
    "net_revenue",
    "cost_of_goods_sold",
    "gross_profit",
    "average_order_value",
    "refunded_orders",
    "cancelled_orders",
]


class ReportValidationError(ValueError):
    """Raised when the published report files do not meet the dashboard contract."""


def load_report_bundle(report_dir: str | Path) -> tuple[dict[str, Any], pd.DataFrame]:
    """Read latest.json and latest_daily_sales.csv from the same report directory."""
    root = Path(report_dir).expanduser().resolve()
    json_path = root / "latest.json"
    csv_path = root / "latest_daily_sales.csv"

    missing = [str(path) for path in (json_path, csv_path) if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "RetailPulse report files are missing: " + ", ".join(missing)
            + ". Run the Airflow pipeline and publish the KPI report first."
        )

    try:
        report = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReportValidationError(f"Could not read latest.json: {exc}") from exc

    if not isinstance(report, dict):
        raise ReportValidationError("latest.json must contain a JSON object.")

    report_version = report.get("report_version", 1)
    if type(report_version) is not int:
        raise ReportValidationError("latest.json field 'report_version' must be an integer.")
    if report_version not in {1, 2}:
        raise ReportValidationError(f"Unsupported report_version: {report_version}.")
    for key in ("all_time_summary", "dataset_range", "customer_segments", "top_products"):
        if key not in report or report[key] is None:
            raise ReportValidationError(f"latest.json is missing required field '{key}'.")
    if not isinstance(report.get("daily_sales"), list):
        raise ReportValidationError("latest.json field 'daily_sales' must be a list.")

    summary_payload = report["all_time_summary"]
    if not isinstance(summary_payload, dict):
        raise ReportValidationError("latest.json field 'all_time_summary' must be an object.")
    if report_version >= 2:
        missing_summary_counts = {"refunded_orders", "cancelled_orders"} - set(summary_payload)
        if missing_summary_counts:
            raise ReportValidationError(
                "Report version 2 is missing all-time summary fields: "
                + ", ".join(sorted(missing_summary_counts))
            )

    if not isinstance(report["dataset_range"], dict):
        raise ReportValidationError("latest.json field 'dataset_range' must be an object.")
    for key in ("customer_segments", "top_products"):
        if not isinstance(report[key], list):
            raise ReportValidationError(f"latest.json field '{key}' must be a list.")

    try:
        daily = pd.read_csv(csv_path)
    except Exception as exc:
        raise ReportValidationError(f"Could not read latest_daily_sales.csv: {exc}") from exc

    missing_columns = sorted(REQUIRED_DAILY_COLUMNS - set(daily.columns))
    if missing_columns:
        raise ReportValidationError(
            "latest_daily_sales.csv is missing required columns: " + ", ".join(missing_columns)
        )
    if report_version >= 2:
        missing_status_columns = sorted(OPTIONAL_DAILY_COLUMNS - set(daily.columns))
        if missing_status_columns:
            raise ReportValidationError(
                "Report version 2 CSV is missing status columns: " + ", ".join(missing_status_columns)
            )

    daily_payload = report["daily_sales"]
    if len(daily_payload) != len(daily):
        raise ReportValidationError(
            f"Report files are out of sync: latest.json has {len(daily_payload)} daily rows, "
            f"but latest_daily_sales.csv has {len(daily)} rows. Refresh the KPI report."
        )

    # Version 1 reports did not include refund/cancellation counts. Keep them
    # nullable instead of fabricating zeroes; version 2 reports include them.
    for column in OPTIONAL_DAILY_COLUMNS:
        if column not in daily.columns:
            daily[column] = pd.NA

    daily["order_date"] = pd.to_datetime(daily["order_date"], errors="coerce")
    if daily["order_date"].isna().any():
        raise ReportValidationError("latest_daily_sales.csv contains an invalid order_date.")

    for column in NUMERIC_DAILY_COLUMNS:
        daily[column] = pd.to_numeric(daily[column], errors="coerce")
        if daily[column].isna().any() and column not in OPTIONAL_DAILY_COLUMNS:
            raise ReportValidationError(f"latest_daily_sales.csv has invalid values in '{column}'.")

    for column in ("region", "channel"):
        if daily[column].isna().any():
            raise ReportValidationError(f"latest_daily_sales.csv has empty values in '{column}'.")

    daily = daily.sort_values(["order_date", "region", "channel"]).reset_index(drop=True)
    return report, daily
