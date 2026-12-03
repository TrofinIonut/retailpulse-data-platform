import csv
import hashlib
import json
from datetime import date

import pytest

from retailpulse.generator import generate_batch
from retailpulse.validation import BatchValidationError, validate_batch


def test_validator_detects_csv_checksum_tampering(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "tamper_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    with (folder / "orders.csv").open("a", encoding="utf-8") as handle:
        handle.write("tampered,row\n")
    with pytest.raises(BatchValidationError, match="SHA-256 mismatch"):
        validate_batch(folder)


def test_validator_detects_missing_source_file(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "missing_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    (folder / "payments.csv").unlink()
    manifest = json.loads((folder / "manifest.json").read_text())
    manifest["files"] = [entry for entry in manifest["files"] if entry["file"] != "payments.csv"]
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BatchValidationError, match="exactly the five required"):
        validate_batch(folder)


def test_validator_rejects_broken_customer_relationship(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "fk_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    orders_path = folder / "orders.csv"
    with orders_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fields = reader.fieldnames
    rows[0]["customer_id"] = "CUST-DOES-NOT-EXIST"
    with orders_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    manifest = json.loads((folder / "manifest.json").read_text())
    for entry in manifest["files"]:
        if entry["file"] == "orders.csv":
            entry["sha256"] = hashlib.sha256(orders_path.read_bytes()).hexdigest()
            entry["bytes"] = orders_path.stat().st_size
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BatchValidationError, match="Unknown customer_id"):
        validate_batch(folder)


def test_validator_rejects_invalid_discount(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "discount_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    items_path = folder / "order_items.csv"
    with items_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fields = reader.fieldnames
    rows[0]["discount_pct"] = "1.50"
    with items_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    manifest = json.loads((folder / "manifest.json").read_text())
    for entry in manifest["files"]:
        if entry["file"] == "order_items.csv":
            entry["sha256"] = hashlib.sha256(items_path.read_bytes()).hexdigest()
            entry["bytes"] = items_path.stat().st_size
            entry["rows"] = len(rows)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BatchValidationError, match="Invalid quantity, unit_price or discount_pct"):
        validate_batch(folder)


def test_validator_rejects_manifest_byte_size_mismatch(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "byte_size_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][0]["bytes"] += 1
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BatchValidationError, match="Byte-size mismatch"):
        validate_batch(folder)


def test_validator_requires_one_payment_for_every_order(tmp_path):
    folder = generate_batch(date(2026, 12, 3), "missing_payment_test", tmp_path, days=2, order_count=20, customer_count=10, product_count=6)
    payments_path = folder / "payments.csv"
    with payments_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fields = reader.fieldnames
    rows.pop()
    with payments_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in manifest["files"]:
        if entry["file"] == "payments.csv":
            entry["sha256"] = hashlib.sha256(payments_path.read_bytes()).hexdigest()
            entry["bytes"] = payments_path.stat().st_size
            entry["rows"] = len(rows)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BatchValidationError, match="exactly one row for every order"):
        validate_batch(folder)
