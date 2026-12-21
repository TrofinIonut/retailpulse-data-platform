import csv
import json
from datetime import date
from decimal import Decimal

import pytest

from retailpulse import reporting


class Cursor:
    def __init__(self, fail=False):
        self.fail = fail
        self.description = []
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass
    def execute(self, query):
        if self.fail:
            raise RuntimeError("query failed")
        if "COALESCE(SUM" in query:
            self.result = (Decimal("12.50"), Decimal("5.00"), 2, 1, 3, 0, 1, date(2026, 12, 3), date(2026, 12, 3))
        elif "mart_daily_sales" in query:
            self.description = [(n,) for n in ("order_date", "region", "channel", "total_orders", "paid_orders", "refunded_orders", "cancelled_orders", "units_sold", "gross_revenue", "discount_amount", "net_revenue", "cost_of_goods_sold", "gross_profit", "average_order_value")]
            self.rows = [(date(2026, 12, 3), "Cluj", "web", 2, 1, 0, 1, 3, Decimal(15), Decimal("2.5"), Decimal("12.5"), Decimal("7.5"), Decimal(5), Decimal("12.5"))]
        else:
            self.description = [("id",)]
            self.rows = []
    def fetchone(self): return self.result
    def fetchall(self): return self.rows


class Connection:
    def __init__(self, cursor): self.c = cursor
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def cursor(self): return self.c


def test_publish_report_json_csv_and_empty_optional_results(tmp_path, monkeypatch):
    monkeypatch.setattr(reporting, "warehouse_connection", lambda: Connection(Cursor()))
    result = reporting.publish_kpi_report("b1", "2026-12-03", "2026-12-03", tmp_path)
    report = json.loads(result.read_text(encoding="utf-8"))
    assert report["report_version"] == 2
    assert report["all_time_summary"]["net_revenue_eur"] == 12.5
    assert len(report["daily_sales"]) == 1
    assert report["top_products"] == report["customer_segments"] == []
    assert (tmp_path / "latest.json").read_bytes() == result.read_bytes()
    with (tmp_path / "latest_daily_sales.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == [
            "order_date", "region", "channel", "total_orders", "paid_orders",
            "refunded_orders", "cancelled_orders", "units_sold", "gross_revenue",
            "discount_amount", "net_revenue", "cost_of_goods_sold", "gross_profit",
            "average_order_value",
        ]
        rows = list(reader)
    assert rows[0]["region"] == report["daily_sales"][0]["region"]
    assert rows[0]["net_revenue"] == "12.5"


def test_query_failure_publishes_no_report(tmp_path, monkeypatch):
    monkeypatch.setattr(reporting, "warehouse_connection", lambda: Connection(Cursor(fail=True)))
    with pytest.raises(RuntimeError, match="query failed"):
        reporting.publish_kpi_report("b1", "a", "b", tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_atomic_write_failure_keeps_existing_file_and_cleans_temp(tmp_path, monkeypatch):
    path = tmp_path / "latest.json"
    path.write_text("old", encoding="utf-8")
    def fail_replace(source, target): raise OSError("replace failed")
    monkeypatch.setattr(reporting.os, "replace", fail_replace)
    with pytest.raises(OSError, match="replace failed"):
        reporting._atomic_write_text(path, "new")
    assert path.read_text(encoding="utf-8") == "old"
    assert list(tmp_path.iterdir()) == [path]


def test_atomic_write_failure_during_file_write_preserves_destination(tmp_path, monkeypatch):
    path = tmp_path / "latest.json"
    original = b'{"previous": true}\n'
    path.write_bytes(original)
    real_fdopen = reporting.os.fdopen

    class BrokenWriter:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self.handle.close()

        def write(self, content):
            self.handle.write(content[:3])
            self.handle.flush()
            raise OSError("injected write failure")

        def flush(self):
            self.handle.flush()

        def fileno(self):
            return self.handle.fileno()

    monkeypatch.setattr(reporting.os, "fdopen", lambda *args, **kwargs: BrokenWriter(real_fdopen(*args, **kwargs)))
    with pytest.raises(OSError, match="injected write failure"):
        reporting._atomic_write_text(path, '{"replacement": true}\n')

    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
