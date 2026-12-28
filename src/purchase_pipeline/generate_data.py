"""Generate reproducible ERP and SCM exports, streaming one order at a time."""
import argparse
import csv
from contextlib import ExitStack
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random

from .exports import HEADERS, RAW, columns
from .generate_customer import generate_customers
from .generate_item import generate_items


def split_quantity(qty: int, rng: Random) -> tuple[int, int]:
    first = rng.randint(1, qty - 1)
    return first, qty - first


def order_rows(po, customer, items, rng, errors):
    """One header per document. Split both reservations and deliveries."""
    ordered = datetime(2026, 1, 1, 9) + timedelta(days=rng.randrange(300))
    confirmed = po % 10 != 0
    yield "purchase_order", ordered, (po, customer, ordered.date(), int(confirmed))
    first_item = rng.choice(items)
    for line in range(1, rng.randint(2, 4) + 1):
        item = first_item if line <= 2 else rng.choice(items)
        qty = rng.randint(10, 500) * 2
        price = Decimal(rng.randint(10000, 900000)) / 100
        stopped = line == 2 and po % 4 == 0
        due = ordered.date() + timedelta(days=14)
        amount = qty * price
        if errors and (po, line) == (1, 1):
            amount += 1
        detail = (po, line, item, qty, price, amount, due, int(stopped))
        yield "purchase_order_detail", ordered, detail
        if not confirmed or stopped:
            continue

        # 두 번째 예약은 일부 발주에서 미확정 또는 중단 상태로 둔다.
        for part, reserved in enumerate(split_quantity(qty, rng), 1):
            req = po * 100 + line * 10 + part
            requested = ordered + timedelta(days=part)
            pending = part == 2 and po % 5 == 3
            halted = part == 2 and po % 5 == 4
            unit = price if part == 1 else price + Decimal("0.50")
            yield "delivery_request", requested, (
                req, customer, requested.date(), int(not pending)
            )
            yield "delivery_request_detail", requested, (
                req, 1, item, unit, reserved, unit * reserved, int(halted), po, line
            )
            if pending or halted or po % 5 == 0:
                continue

            shipments = split_quantity(reserved, rng) if reserved > 1 else (reserved,)
            for shipment, shipped in enumerate(shipments, 1):
                if shipment == 2 and po % 5 == 2:
                    continue
                scm = req * 10 + shipment
                erp = scm + 1_000_000_000
                sent = requested + timedelta(days=shipment)
                posted = sent + timedelta(hours=rng.randint(1, 36))
                values = (item, unit, shipped, unit * shipped)
                yield "scm_delivery", sent, (scm, sent.date(), customer)
                yield "scm_delivery_detail", sent, (scm, 1, *values, req, 1)
                if errors and (po, line, part, shipment) == (1, 1, 1, 1):
                    continue
                yield "delivery", posted, (erp, posted.date(), customer)
                yield "delivery_detail", posted, (erp, 1, *values)
                progress = (po, line, erp, 1, shipped)
                yield "delivery_progress", posted, progress
                if errors and (po, line, part, shipment) == (1, 1, 2, 1):
                    yield "delivery_progress", posted, (po, 2, erp, 1, shipped)


def generate_exports(output: Path, orders=100, seed=42, errors=False):
    if not 1 <= orders <= 1_000_000:
        raise ValueError("orders must be between 1 and 1,000,000")
    customers = generate_customers(seed)
    items = generate_items(seed)
    active = [item["ItemSeq"] for item in items if item["IsActive"]]
    rng = Random(seed)
    output.mkdir(parents=True, exist_ok=True)
    with ExitStack() as files:
        writers = {}
        for table in HEADERS:
            path = output / f"{table}.csv"
            file = files.enter_context(path.open("w", newline="", encoding="utf-8-sig"))
            writers[table] = csv.writer(file)
            writers[table].writerow(columns(table))
        for table, rows in (("customer", customers), ("item", items)):
            for row in rows:
                fields = columns(table)
                writers[table].writerow(row[field] for field in fields)
        for po in range(1, orders + 1):
            customer = rng.choice(customers)["CustSeq"]
            for table, timestamp, values in order_rows(po, customer, active, rng, errors):
                user = 1 + (po + seed) % 10
                writers[table].writerow((*values, user, timestamp))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--errors", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or (RAW.parent / "errors" if args.errors else RAW)
    generate_exports(output, args.orders, args.seed, args.errors)
    print(f"Generated {len(HEADERS)} CSV files in {output}")


if __name__ == "__main__":
    main()
