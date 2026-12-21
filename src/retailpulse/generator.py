"""Deterministic synthetic retail source-batch generator."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import tempfile
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

CUSTOMER_FIELDS = [
    "customer_id", "first_name", "last_name", "email", "city", "region",
    "country", "customer_segment", "signup_date",
]
PRODUCT_FIELDS = ["product_id", "product_name", "category", "unit_cost", "list_price"]
ORDER_FIELDS = ["order_id", "customer_id", "order_ts", "status", "channel", "currency"]
ITEM_FIELDS = ["order_item_id", "order_id", "product_id", "quantity", "unit_price", "discount_pct"]
PAYMENT_FIELDS = ["payment_id", "order_id", "payment_ts", "payment_method", "amount", "payment_status"]

FIRST_NAMES = ["Alex", "Mara", "Daniel", "Ioana", "David", "Elena", "Matei", "Sofia", "Lucas", "Ana", "Radu", "Eva", "Andrei", "Nora", "Victor", "Mia"]
LAST_NAMES = ["Popa", "Ionescu", "Stan", "Dumitru", "Marin", "Georgescu", "Rusu", "Moldovan", "Dobre", "Toma", "Matei", "Enache"]
CITIES = [
    ("Bucharest", "Bucharest"), ("Cluj-Napoca", "Cluj"), ("Timisoara", "Timis"),
    ("Iasi", "Iasi"), ("Brasov", "Brasov"), ("Constanta", "Constanta"),
    ("Sibiu", "Sibiu"), ("Oradea", "Bihor"), ("Arad", "Arad"), ("Craiova", "Dolj"),
]
CATEGORIES = ["Electronics", "Home", "Sports", "Books", "Beauty", "Fashion"]
PRODUCT_ADJECTIVES = ["Everyday", "Compact", "Premium", "Essential", "Smart", "Classic", "Urban", "Travel"]
PRODUCT_NOUNS = ["Bottle", "Lamp", "Backpack", "Headphones", "Towel", "Notebook", "Speaker", "Mug", "Mat", "Charger"]


def _money(value: Decimal | float) -> str:
    return str(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _write_csv(path: Path, fields: list[str], rows: Iterable[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="raise")
            writer.writeheader()
            for row in rows:
                writer.writerow(row)
                count += 1
            handle.flush()
        os.replace(temporary, path)
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise
    return count


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=path.parent, prefix=path.name + ".", delete=False, suffix=".tmp") as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
        os.replace(temporary, path)
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def generate_batch(
    batch_date: date,
    batch_id: str,
    output_root: Path,
    days: int = 30,
    order_count: int = 5000,
    customer_count: int = 1000,
    product_count: int = 60,
) -> Path:
    """Generate a reproducible batch and manifest; same arguments yield same data."""
    if not batch_id or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for ch in batch_id):
        raise ValueError("batch_id may contain only letters, digits, underscores and hyphens")
    if days < 1 or days > 365:
        raise ValueError("days must be between 1 and 365")
    if order_count < 1 or order_count > 100_000:
        raise ValueError("order_count must be between 1 and 100000")
    if customer_count < 1 or product_count < 1:
        raise ValueError("customer_count and product_count must be positive")

    seed_text = f"retailpulse-v1|{batch_date.isoformat()}|{batch_id}|{days}|{order_count}"
    seed = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:16], 16)
    rng = random.Random(seed)
    master_rng = random.Random(20261203 + customer_count * 101 + product_count * 1009)
    folder = Path(output_root) / batch_id
    folder.mkdir(parents=True, exist_ok=True)
    start_date = batch_date - timedelta(days=days - 1)

    customer_rows = []
    for number in range(1, customer_count + 1):
        first = master_rng.choice(FIRST_NAMES)
        last = master_rng.choice(LAST_NAMES)
        city, region = master_rng.choice(CITIES)
        customer_rows.append({
            "customer_id": f"CUST-{number:05d}",
            "first_name": first,
            "last_name": last,
            "email": f"customer{number:05d}@example.test",
            "city": city,
            "region": region,
            "country": "RO",
            "customer_segment": master_rng.choices(["consumer", "business", "student"], weights=[72, 18, 10])[0],
            "signup_date": (date(2024, 1, 1) - timedelta(days=master_rng.randint(1, 540))).isoformat(),
        })

    product_rows = []
    for number in range(1, product_count + 1):
        category = CATEGORIES[(number - 1) % len(CATEGORIES)]
        cost = Decimal(master_rng.randrange(350, 18_000)) / Decimal(100)
        markup = Decimal(master_rng.randrange(120, 260)) / Decimal(100)
        price = (cost * markup).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        product_rows.append({
            "product_id": f"PROD-{number:04d}",
            "product_name": f"{PRODUCT_ADJECTIVES[(number - 1) % len(PRODUCT_ADJECTIVES)]} {PRODUCT_NOUNS[(number * 3) % len(PRODUCT_NOUNS)]} {number:02d}",
            "category": category,
            "unit_cost": _money(cost),
            "list_price": _money(price),
        })

    order_rows, item_rows, payment_rows = [], [], []
    order_statuses = ["completed", "shipped", "processing", "cancelled"]
    order_weights = [45, 28, 17, 10]
    payment_statuses = ["captured", "pending", "failed", "refunded"]
    payment_weights = [87, 5, 5, 3]
    channels = ["web", "mobile", "marketplace", "store"]
    methods = ["card", "wallet", "bank_transfer", "cash"]

    for number in range(1, order_count + 1):
        order_id = f"ORD-{batch_id}-{number:06d}"
        customer = rng.choice(customer_rows)
        order_day = start_date + timedelta(days=rng.randrange(days))
        order_time = time(rng.randrange(8, 23), rng.randrange(0, 60), rng.randrange(0, 60))
        order_ts = datetime.combine(order_day, order_time).replace(tzinfo=timezone.utc)
        status = rng.choices(order_statuses, weights=order_weights, k=1)[0]
        channel = rng.choice(channels)
        order_rows.append({
            "order_id": order_id,
            "customer_id": customer["customer_id"],
            "order_ts": order_ts.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "status": status,
            "channel": channel,
            "currency": "EUR",
        })

        line_count = rng.choices([1, 2, 3, 4], weights=[45, 32, 17, 6], k=1)[0]
        line_total = Decimal("0.00")
        selected = rng.sample(product_rows, k=min(line_count, len(product_rows)))
        for line_number, product in enumerate(selected, 1):
            quantity = rng.choices([1, 2, 3], weights=[78, 19, 3], k=1)[0]
            unit_price = Decimal(product["list_price"])
            discount_pct = Decimal(rng.choice(["0.00", "0.05", "0.10", "0.15", "0.20"]))
            line_total += (unit_price * quantity * (Decimal("1.00") - discount_pct)).quantize(Decimal("0.01"))
            item_rows.append({
                "order_item_id": f"{order_id}-L{line_number}",
                "order_id": order_id,
                "product_id": product["product_id"],
                "quantity": quantity,
                "unit_price": _money(unit_price),
                "discount_pct": _money(discount_pct),
            })

        if status == "cancelled":
            payment_status = rng.choices(["refunded", "failed", "pending"], weights=[55, 35, 10], k=1)[0]
        else:
            payment_status = rng.choices(payment_statuses, weights=payment_weights, k=1)[0]
        payment_ts = order_ts + timedelta(minutes=rng.randint(1, 25))
        payment_rows.append({
            "payment_id": f"PAY-{batch_id}-{number:06d}",
            "order_id": order_id,
            "payment_ts": payment_ts.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "payment_method": rng.choice(methods),
            "amount": _money(line_total),
            "payment_status": payment_status,
        })

    datasets = {
        "customers.csv": (CUSTOMER_FIELDS, customer_rows),
        "products.csv": (PRODUCT_FIELDS, product_rows),
        "orders.csv": (ORDER_FIELDS, order_rows),
        "order_items.csv": (ITEM_FIELDS, item_rows),
        "payments.csv": (PAYMENT_FIELDS, payment_rows),
    }
    file_entries = []
    for filename, (fields, rows) in datasets.items():
        path = folder / filename
        count = _write_csv(path, fields, rows)
        file_entries.append({"file": filename, "rows": count, "sha256": _sha256(path), "bytes": path.stat().st_size})

    manifest = {
        "project": "retailpulse",
        "manifest_version": 1,
        "batch_id": batch_id,
        "logical_date": batch_date.isoformat(),
        "batch_date": batch_date.isoformat(),
        "dataset_start": start_date.isoformat(),
        "dataset_end": batch_date.isoformat(),
        "seed": seed,
        "files": file_entries,
    }
    _atomic_json(folder / "manifest.json", manifest)
    return folder
