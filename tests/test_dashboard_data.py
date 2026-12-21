import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "dashboard"))
from data import load_report_bundle


def test_loads_valid_current_report_bundle(tmp_path):
    report = {
        "project": "RetailPulse",
        "report_version": 2,
        "all_time_summary": {"refunded_orders": 0, "cancelled_orders": 0},
        "dataset_range": {"start": "2026-12-03", "end": "2026-12-03"},
        "customer_segments": [],
        "top_products": [],
        "daily_sales": [{"order_date": "2026-12-03", "region": "Cluj", "channel": "web"}],
    }
    (tmp_path / "latest.json").write_text(json.dumps(report), encoding="utf-8")
    (tmp_path / "latest_daily_sales.csv").write_text(
        "order_date,region,channel,total_orders,paid_orders,units_sold,gross_revenue,discount_amount,net_revenue,cost_of_goods_sold,gross_profit,average_order_value,refunded_orders,cancelled_orders\n"
        "2026-12-03,Cluj,web,1,1,2,20.00,0.00,20.00,12.00,8.00,20.00,0,0\n",
        encoding="utf-8",
    )

    loaded_report, daily = load_report_bundle(tmp_path)

    assert loaded_report == report
    assert len(daily) == 1
    assert daily.loc[0, "order_date"] == pd.Timestamp("2026-12-03")
    assert daily.loc[0, "net_revenue"] == 20.0
    assert daily.loc[0, "refunded_orders"] == 0


def test_missing_report_file_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="report files are missing"):
        load_report_bundle(tmp_path)


def write_bundle(path, version=2, csv_header=None, rows=None, json_changes=None):
    report = {"report_version": version, "all_time_summary": {"refunded_orders": 0, "cancelled_orders": 0},
              "dataset_range": {}, "customer_segments": [], "top_products": [],
              "daily_sales": [{"order_date": "2026-12-03"}]}
    report.update(json_changes or {})
    (path / "latest.json").write_text(json.dumps(report), encoding="utf-8")
    header = csv_header or "order_date,region,channel,total_orders,paid_orders,units_sold,gross_revenue,discount_amount,net_revenue,cost_of_goods_sold,gross_profit,average_order_value,refunded_orders,cancelled_orders"
    row = rows if rows is not None else "2026-12-03,Cluj,web,1,1,2,20,0,20,12,8,20,0,0"
    (path / "latest_daily_sales.csv").write_text(header + "\n" + row + "\n", encoding="utf-8")


def test_unsupported_version_is_rejected(tmp_path):
    write_bundle(tmp_path, json_changes={"report_version": 3})
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match="Unsupported report_version: 3"):
        load_report_bundle(tmp_path)


@pytest.mark.parametrize("value", [2.0, True, "2", None])
def test_non_integer_report_version_is_rejected(tmp_path, value):
    write_bundle(tmp_path, json_changes={"report_version": value})
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match="report_version.*must be an integer"):
        load_report_bundle(tmp_path)


def test_missing_report_version_defaults_to_version_one(tmp_path):
    write_bundle(tmp_path, version=1, csv_header="order_date,region,channel,total_orders,paid_orders,units_sold,gross_revenue,discount_amount,net_revenue,cost_of_goods_sold,gross_profit,average_order_value", rows="2026-12-03,Cluj,web,1,1,2,20,0,20,12,8,20")
    report_path = tmp_path / "latest.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    del report["report_version"]
    report_path.write_text(json.dumps(report), encoding="utf-8")
    loaded, frame = load_report_bundle(tmp_path)
    assert "report_version" not in loaded
    assert pd.isna(frame.loc[0, "refunded_orders"])


@pytest.mark.parametrize("value", [{"one": "row"}, "row", 1, True, None])
def test_daily_sales_requires_json_list(tmp_path, value):
    write_bundle(tmp_path, json_changes={"daily_sales": value})
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match="daily_sales.*must be a list"):
        load_report_bundle(tmp_path)


@pytest.mark.parametrize("field", ["all_time_summary", "dataset_range", "customer_segments", "top_products"])
def test_null_required_json_field_has_clear_error(tmp_path, field):
    write_bundle(tmp_path, json_changes={field: None})
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match=f"missing required field '{field}'"):
        load_report_bundle(tmp_path)


@pytest.mark.parametrize("field,value", [
    ("all_time_summary", []),
    ("dataset_range", []),
    ("customer_segments", {}),
    ("top_products", "not-a-list"),
    ("daily_sales", {}),
])
def test_wrong_container_type_has_clear_error(tmp_path, field, value):
    write_bundle(tmp_path, json_changes={field: value})
    from data import ReportValidationError
    with pytest.raises(ReportValidationError):
        load_report_bundle(tmp_path)


def test_version_one_compatibility_and_bad_json(tmp_path):
    write_bundle(tmp_path, version=1, csv_header="order_date,region,channel,total_orders,paid_orders,units_sold,gross_revenue,discount_amount,net_revenue,cost_of_goods_sold,gross_profit,average_order_value", rows="2026-12-03,Cluj,web,1,1,2,20,0,20,12,8,20")
    _, frame = load_report_bundle(tmp_path)
    assert pd.isna(frame.loc[0, "refunded_orders"])
    (tmp_path / "latest.json").write_text("{broken", encoding="utf-8")
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match="Could not read latest.json"):
        load_report_bundle(tmp_path)


@pytest.mark.parametrize("header,row,pattern", [
    ("order_date,region,channel", "2026-12-03,Cluj,web", "missing required columns"),
    (None, "not-a-date,Cluj,web,1,1,2,20,0,20,12,8,20,0,0", "invalid order_date"),
    (None, "2026-12-03,Cluj,web,bad,1,2,20,0,20,12,8,20,0,0", "invalid values in 'total_orders'"),
])
def test_invalid_csv_contract(tmp_path, header, row, pattern):
    write_bundle(tmp_path, csv_header=header, rows=row)
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match=pattern):
        load_report_bundle(tmp_path)


def test_json_csv_row_mismatch(tmp_path):
    write_bundle(tmp_path, rows="")
    from data import ReportValidationError
    with pytest.raises(ReportValidationError, match="out of sync"):
        load_report_bundle(tmp_path)
