from datetime import date

import pytest

from retailpulse import ingestion
from retailpulse.generator import generate_batch
from retailpulse.validation import validate_batch


class FakeCursor:
    def __init__(self, previous=None, fail_at=None, counts=None):
        self.previous = previous
        self.fail_at = fail_at
        self.counts = counts or {name: 2 for name in ingestion.STAGE_DDL}
        self.statements = []
        self.closed = False
        self._fetch = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.closed = True

    def execute(self, sql, params=None):
        self.statements.append(sql)
        if self.fail_at and self.fail_at in sql:
            raise RuntimeError("injected database failure")
        if "SELECT manifest_sha256" in sql:
            self._fetch = self.previous
        elif sql.startswith("SELECT COUNT(*)"):
            name = sql.split("stage_", 1)[1]
            self._fetch = (self.counts[name],)

    def copy_expert(self, sql, handle):
        self.statements.append(sql)
        if self.fail_at == "COPY":
            raise RuntimeError("injected database failure")

    def fetchone(self):
        return self._fetch


class FakeConnection:
    def __init__(self, cursor):
        self.fake_cursor = cursor
        self.closed = False
        self.committed = False
        self.rolled_back = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        self.committed = exc_type is None
        self.rolled_back = exc_type is not None
        self.close()

    def cursor(self):
        return self.fake_cursor

    def close(self):
        self.closed = True


def setup_batch(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "ingest_test", tmp_path, days=2, order_count=2, customer_count=2, product_count=2)
    validated = validate_batch(folder)
    return folder, validated


def invoke(folder, validated):
    return ingestion.ingest_batch(folder, validated.batch_id, validated.manifest_sha256,
                                  validated.dataset_start.isoformat(), validated.dataset_end.isoformat(),
                                  validated.row_counts)


def test_success_loads_in_expected_order_and_closes_resources(tmp_path, monkeypatch):
    folder, batch = setup_batch(tmp_path)
    cursor = FakeCursor(counts=batch.row_counts)
    conn = FakeConnection(cursor)
    monkeypatch.setattr(ingestion, "warehouse_connection", lambda: conn)
    result = invoke(folder, batch)
    assert result["status"] == "loaded"
    copies = [s for s in cursor.statements if s.startswith("COPY stage_")]
    assert [s.split("COPY stage_", 1)[1].split(" ", 1)[0] for s in copies] == list(ingestion.STAGE_DDL)
    assert "INSERT INTO raw.batch_history" in cursor.statements[-1]
    assert conn.committed and not conn.rolled_back and conn.closed and cursor.closed


@pytest.mark.parametrize("previous, expected", [
    (("hash", {"orders": 2}), "already_loaded"),
    (("different", {}), "different manifest hash"),
])
def test_existing_batch_behavior(tmp_path, monkeypatch, previous, expected):
    folder, batch = setup_batch(tmp_path)
    actual_previous = (batch.manifest_sha256, previous[1]) if previous[0] == "hash" else previous
    cursor = FakeCursor(previous=actual_previous)
    conn = FakeConnection(cursor)
    monkeypatch.setattr(ingestion, "warehouse_connection", lambda: conn)
    if expected == "already_loaded":
        assert invoke(folder, batch)["status"] == expected
        mutation_prefixes = ("INSERT", "UPDATE", "DELETE", "COPY")
        assert not any(statement.lstrip().upper().startswith(mutation_prefixes) for statement in cursor.statements)
    else:
        with pytest.raises(ValueError, match=expected):
            invoke(folder, batch)
    assert conn.closed and cursor.closed


def test_invalid_batch_rejected_before_connection(tmp_path, monkeypatch):
    folder, batch = setup_batch(tmp_path)
    (folder / "orders.csv").write_text("bad", encoding="utf-8")
    monkeypatch.setattr(ingestion, "warehouse_connection", lambda: pytest.fail("database accessed"))
    with pytest.raises(ValueError):
        invoke(folder, batch)


@pytest.mark.parametrize("fail_at", ["COPY", "INSERT INTO raw.products"])
def test_database_failures_roll_back_and_close_resources(tmp_path, monkeypatch, fail_at):
    folder, batch = setup_batch(tmp_path)
    import csv
    with (folder / "order_items.csv").open(encoding="utf-8", newline="") as handle:
        item_count = sum(1 for _ in csv.DictReader(handle))
    counts = {"customers": 2, "products": 2, "orders": 2, "order_items": item_count, "payments": 2}
    cursor = FakeCursor(fail_at=fail_at, counts=counts)
    conn = FakeConnection(cursor)
    monkeypatch.setattr(ingestion, "warehouse_connection", lambda: conn)
    with pytest.raises(RuntimeError, match="injected"):
        invoke(folder, batch)
    assert conn.rolled_back and not conn.committed
    assert conn.closed and cursor.closed
