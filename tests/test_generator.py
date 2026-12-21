import csv
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest

from retailpulse import generator
from retailpulse.generator import generate_batch
from retailpulse.validation import BatchValidationError, validate_batch


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_rows(path: Path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_generator_writes_expected_batch_and_manifest(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "test_batch", tmp_path, days=5, order_count=100, customer_count=25, product_count=8)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["batch_id"] == "test_batch"
    assert len(read_rows(folder / "customers.csv")) == 25
    assert len(read_rows(folder / "products.csv")) == 8
    assert len(read_rows(folder / "orders.csv")) == 100
    assert len(read_rows(folder / "payments.csv")) == 100
    assert len(read_rows(folder / "order_items.csv")) >= 100
    assert validate_batch(folder).batch_id == "test_batch"


def test_same_inputs_produce_identical_csv_files(tmp_path):
    one = generate_batch(date(2026, 12, 3), "same_seed", tmp_path / "one", days=3, order_count=60, customer_count=12, product_count=6)
    two = generate_batch(date(2026, 12, 3), "same_seed", tmp_path / "two", days=3, order_count=60, customer_count=12, product_count=6)
    for filename in ["customers.csv", "products.csv", "orders.csv", "order_items.csv", "payments.csv", "manifest.json"]:
        assert file_hash(one / filename) == file_hash(two / filename)


def test_batch_id_is_restricted_to_safe_path_characters(tmp_path):
    try:
        generate_batch(date(2026, 12, 3), "../escape", tmp_path, days=1, order_count=1)
    except ValueError as exc:
        assert "batch_id" in str(exc)
    else:
        raise AssertionError("unsafe batch id was accepted")


def test_customer_and_product_reference_data_is_stable_across_daily_batches(tmp_path):
    first = generate_batch(date(2026, 12, 3), "daily_20261203", tmp_path / "first", days=1, order_count=15, customer_count=25, product_count=8)
    second = generate_batch(date(2026, 12, 4), "daily_20261204", tmp_path / "second", days=1, order_count=15, customer_count=25, product_count=8)
    for filename in ["customers.csv", "products.csv"]:
        assert file_hash(first / filename) == file_hash(second / filename)


def test_csv_write_failure_preserves_destination_and_cleans_temp(tmp_path, monkeypatch):
    destination = tmp_path / "orders.csv"
    destination.write_bytes(b"existing valid content\n")
    original = destination.read_bytes()

    class BrokenRows:
        def __iter__(self):
            yield {"id": "first"}
            raise OSError("injected write failure")

    with pytest.raises(OSError, match="injected"):
        generator._write_csv(destination, ["id"], BrokenRows())

    assert destination.read_bytes() == original
    assert list(tmp_path.glob("orders.csv.*.tmp")) == []


def test_manifest_write_failure_preserves_old_manifest_and_cleans_temp(tmp_path, monkeypatch):
    path = tmp_path / "manifest.json"
    path.write_bytes(b'{"previous": true}\n')
    original = path.read_bytes()

    def fail_dump(payload, handle, **kwargs):
        handle.write("partial")
        raise OSError("injected serialization failure")

    monkeypatch.setattr(generator.json, "dump", fail_dump)
    with pytest.raises(OSError, match="injected"):
        generator._atomic_json(path, {"new": True})

    assert path.read_bytes() == original
    assert list(tmp_path.glob("manifest.json.*.tmp")) == []


def test_inconsistent_csv_publication_is_rejected(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "interrupted", tmp_path, days=2, order_count=8, customer_count=4, product_count=3)
    orders = folder / "orders.csv"
    orders.write_bytes(orders.read_bytes() + b"incomplete row\n")
    with pytest.raises(BatchValidationError, match="SHA-256 mismatch for orders.csv"):
        validate_batch(folder)


def test_generated_csv_headers_counts_and_manifest_checksums(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "contract", tmp_path, days=2, order_count=8, customer_count=4, product_count=3)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    expected_headers = {
        "customers.csv": generator.CUSTOMER_FIELDS,
        "products.csv": generator.PRODUCT_FIELDS,
        "orders.csv": generator.ORDER_FIELDS,
        "order_items.csv": generator.ITEM_FIELDS,
        "payments.csv": generator.PAYMENT_FIELDS,
    }
    for entry in manifest["files"]:
        path = folder / entry["file"]
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            assert reader.fieldnames == expected_headers[entry["file"]]
            assert sum(1 for _ in reader) == entry["rows"]
        assert file_hash(path) == entry["sha256"]
    assert validate_batch(folder).batch_id == "contract"
