"""Strict source-batch contract and referential-integrity validation."""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from retailpulse.generator import (
    CUSTOMER_FIELDS,
    ITEM_FIELDS,
    ORDER_FIELDS,
    PAYMENT_FIELDS,
    PRODUCT_FIELDS,
)

EXPECTED_FIELDS = {
    "customers.csv": CUSTOMER_FIELDS,
    "products.csv": PRODUCT_FIELDS,
    "orders.csv": ORDER_FIELDS,
    "order_items.csv": ITEM_FIELDS,
    "payments.csv": PAYMENT_FIELDS,
}
ALLOWED_SEGMENTS = {"consumer", "business", "student"}
ALLOWED_ORDER_STATUSES = {"completed", "shipped", "processing", "cancelled"}
ALLOWED_CHANNELS = {"web", "mobile", "marketplace", "store"}
ALLOWED_PAYMENT_STATUSES = {"captured", "pending", "failed", "refunded"}
ALLOWED_PAYMENT_METHODS = {"card", "wallet", "bank_transfer", "cash"}


class BatchValidationError(ValueError):
    """Raised when a source batch violates its published data contract."""


@dataclass(frozen=True)
class ValidatedBatch:
    batch_id: str
    dataset_start: date
    dataset_end: date
    row_counts: dict[str, int]
    manifest_sha256: str


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decimal(value: str, field: str, row_number: int) -> Decimal:
    try:
        result = Decimal(value)
    except (InvalidOperation, TypeError):
        raise BatchValidationError(f"{field} must be a decimal at row {row_number}") from None
    if not result.is_finite():
        raise BatchValidationError(f"{field} must be finite at row {row_number}")
    return result


def _read_csv(path: Path, expected_fields: list[str]) -> list[dict[str, str]]:
    if not path.is_file():
        raise BatchValidationError(f"Required source file is missing: {path.name}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != expected_fields:
            raise BatchValidationError(
                f"Invalid header in {path.name}. Expected {expected_fields}, received {reader.fieldnames}"
            )
        rows = list(reader)
    for row_number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise BatchValidationError(f"Malformed column count in {path.name} at row {row_number}")
    return rows


def validate_batch(batch_dir: Path) -> ValidatedBatch:
    batch_dir = Path(batch_dir)
    manifest_path = batch_dir / "manifest.json"
    if not manifest_path.is_file():
        raise BatchValidationError("manifest.json is missing")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BatchValidationError(f"manifest.json cannot be read: {exc}") from exc

    if not isinstance(manifest, dict):
        raise BatchValidationError("manifest.json must contain a JSON object")
    if manifest.get("project") != "retailpulse" or manifest.get("manifest_version") != 1:
        raise BatchValidationError("Unsupported source manifest project or version")
    batch_id = str(manifest.get("batch_id", ""))
    if batch_id != batch_dir.name or not batch_id:
        raise BatchValidationError("Manifest batch_id does not match the batch directory")

    manifest_files = manifest.get("files", [])
    if not isinstance(manifest_files, list):
        raise BatchValidationError("Manifest files must be a list")
    file_specs = {entry.get("file"): entry for entry in manifest_files if isinstance(entry, dict)}
    if len(file_specs) != len(manifest_files) or set(file_specs) != set(EXPECTED_FIELDS):
        raise BatchValidationError("Manifest must describe exactly the five required CSV files")

    tables: dict[str, list[dict[str, str]]] = {}
    row_counts: dict[str, int] = {}
    for filename, fields in EXPECTED_FIELDS.items():
        path = batch_dir / filename
        spec = file_specs[filename]
        if not path.is_file():
            raise BatchValidationError(f"Required source file is missing: {filename}")
        actual_hash = _sha256(path)
        if actual_hash != spec.get("sha256"):
            raise BatchValidationError(f"SHA-256 mismatch for {filename}")
        if path.stat().st_size != int(spec.get("bytes", -1)):
            raise BatchValidationError(f"Byte-size mismatch for {filename}")
        rows = _read_csv(path, fields)
        if len(rows) != int(spec.get("rows", -1)):
            raise BatchValidationError(f"Row-count mismatch for {filename}")
        tables[filename] = rows
        row_counts[filename.removesuffix(".csv")] = len(rows)

    customers, products = tables["customers.csv"], tables["products.csv"]
    orders, items, payments = tables["orders.csv"], tables["order_items.csv"], tables["payments.csv"]

    def ensure_unique(rows: list[dict[str, str]], key: str, source: str) -> set[str]:
        values = [row[key] for row in rows]
        if len(values) != len(set(values)):
            raise BatchValidationError(f"Duplicate {key} values in {source}")
        return set(values)

    customer_ids = ensure_unique(customers, "customer_id", "customers.csv")
    product_ids = ensure_unique(products, "product_id", "products.csv")
    order_ids = ensure_unique(orders, "order_id", "orders.csv")
    ensure_unique(items, "order_item_id", "order_items.csv")
    ensure_unique(payments, "payment_id", "payments.csv")
    payment_order_ids = ensure_unique(payments, "order_id", "payments.csv")
    if payment_order_ids != order_ids:
        raise BatchValidationError("Payments must include exactly one row for every order")
    if not customers or not products or not orders:
        raise BatchValidationError("Customers, products and orders must not be empty")

    for row_number, row in enumerate(customers, start=2):
        if not row["email"].endswith("@example.test"):
            raise BatchValidationError(f"Synthetic customer email must use example.test at row {row_number}")
        if row["customer_segment"] not in ALLOWED_SEGMENTS:
            raise BatchValidationError(f"Unknown customer segment at row {row_number}")
        try:
            date.fromisoformat(row["signup_date"])
        except ValueError:
            raise BatchValidationError(f"Invalid signup_date at row {row_number}") from None

    for row_number, row in enumerate(products, start=2):
        cost = _decimal(row["unit_cost"], "unit_cost", row_number)
        price = _decimal(row["list_price"], "list_price", row_number)
        if cost < 0 or price <= 0 or price < cost:
            raise BatchValidationError(f"Invalid unit_cost/list_price relationship at row {row_number}")

    signup_dates = {customer["customer_id"]: date.fromisoformat(customer["signup_date"]) for customer in customers}
    order_timestamps: dict[str, datetime] = {}
    for row_number, row in enumerate(orders, start=2):
        if row["customer_id"] not in customer_ids:
            raise BatchValidationError(f"Unknown customer_id in orders.csv at row {row_number}")
        if row["status"] not in ALLOWED_ORDER_STATUSES or row["channel"] not in ALLOWED_CHANNELS:
            raise BatchValidationError(f"Unsupported order status or channel at row {row_number}")
        if row["currency"] != "EUR":
            raise BatchValidationError(f"Unsupported currency at row {row_number}")
        try:
            order_timestamp = datetime.fromisoformat(row["order_ts"].replace("Z", "+00:00"))
        except ValueError:
            raise BatchValidationError(f"Invalid order_ts at row {row_number}") from None
        if order_timestamp.tzinfo is None or order_timestamp.utcoffset() is None:
            raise BatchValidationError(f"order_ts must include a timezone at row {row_number}")
        if signup_dates[row["customer_id"]] > order_timestamp.date():
            raise BatchValidationError(f"Customer signup_date occurs after order_ts at row {row_number}")
        order_timestamps[row["order_id"]] = order_timestamp

    order_totals: dict[str, Decimal] = {order_id: Decimal("0.00") for order_id in order_ids}
    item_counts: dict[str, int] = {order_id: 0 for order_id in order_ids}
    for row_number, row in enumerate(items, start=2):
        if row["order_id"] not in order_ids or row["product_id"] not in product_ids:
            raise BatchValidationError(f"Unknown order_id or product_id in order_items.csv at row {row_number}")
        try:
            quantity = int(row["quantity"])
        except (TypeError, ValueError):
            raise BatchValidationError(f"quantity must be an integer at row {row_number}") from None
        unit_price = _decimal(row["unit_price"], "unit_price", row_number)
        discount = _decimal(row["discount_pct"], "discount_pct", row_number)
        if quantity < 1 or unit_price <= 0 or discount < 0 or discount > Decimal("0.80"):
            raise BatchValidationError(f"Invalid quantity, unit_price or discount_pct at row {row_number}")
        order_totals[row["order_id"]] += (unit_price * quantity * (Decimal(1) - discount)).quantize(Decimal("0.01"))
        item_counts[row["order_id"]] += 1

    if any(count == 0 for count in item_counts.values()):
        raise BatchValidationError("Every order must contain at least one order item")

    for row_number, row in enumerate(payments, start=2):
        if row["order_id"] not in order_ids:
            raise BatchValidationError(f"Unknown order_id in payments.csv at row {row_number}")
        amount = _decimal(row["amount"], "payment amount", row_number)
        if amount <= 0 or row["payment_status"] not in ALLOWED_PAYMENT_STATUSES:
            raise BatchValidationError(f"Invalid payment amount or status at row {row_number}")
        if row["payment_method"] not in ALLOWED_PAYMENT_METHODS:
            raise BatchValidationError(f"Invalid payment method at row {row_number}")
        if abs(amount - order_totals[row["order_id"]]) > Decimal("0.02"):
            raise BatchValidationError(f"Payment/order total mismatch for {row['order_id']}")
        try:
            payment_timestamp = datetime.fromisoformat(row["payment_ts"].replace("Z", "+00:00"))
        except ValueError:
            raise BatchValidationError(f"Invalid payment_ts at row {row_number}") from None
        if payment_timestamp.tzinfo is None or payment_timestamp.utcoffset() is None:
            raise BatchValidationError(f"payment_ts must include a timezone at row {row_number}")
        if payment_timestamp < order_timestamps[row["order_id"]]:
            raise BatchValidationError(f"payment_ts occurs before order_ts at row {row_number}")

    try:
        start = date.fromisoformat(manifest["dataset_start"])
        end = date.fromisoformat(manifest["dataset_end"])
        batch_date = date.fromisoformat(manifest["batch_date"])
        logical_date = date.fromisoformat(manifest["logical_date"])
        if end != batch_date or batch_date != logical_date:
            raise ValueError("dataset_end, batch_date and logical_date must match")
        if start > end:
            raise ValueError("dataset_start is after dataset_end")
        if any(not start <= timestamp.date() <= end for timestamp in order_timestamps.values()):
            raise ValueError("order timestamp falls outside manifest date range")
    except (KeyError, ValueError) as exc:
        raise BatchValidationError(f"Invalid manifest date range: {exc}") from exc

    manifest_hash = _sha256(manifest_path)
    return ValidatedBatch(batch_id, start, end, row_counts, manifest_hash)
