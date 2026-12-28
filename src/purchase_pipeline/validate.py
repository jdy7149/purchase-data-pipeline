"""Validate a complete source snapshot in parent-before-child order."""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from decimal import localcontext
from pathlib import Path
from tempfile import TemporaryDirectory

from .exports import HEADERS, RAW, columns
from .extract import iter_csv
from .transform import parse_value, target_columns

KEYS = {
    "customer": ("CustSeq",),
    "item": ("ItemSeq",),
    "purchase_order": ("POSeq",),
    "purchase_order_detail": ("POSeq", "POSerl"),
    "delivery_request": ("DelvReqSeq",),
    "delivery_request_detail": ("DelvReqSeq", "DelvReqSerl"),
    "scm_delivery": ("DelvSeq",),
    "scm_delivery_detail": ("DelvSeq", "DelvSerl"),
    "delivery": ("DelvSeq",),
    "delivery_detail": ("DelvSeq", "DelvSerl"),
    "delivery_progress": ("ToSeq", "ToSerl"),
}
PARENTS = {
    "purchase_order": ["customer"],
    "purchase_order_detail": ["purchase_order", "item"],
    "delivery_request": ["customer"],
    "delivery_request_detail": ["delivery_request", "item", "purchase_order_detail"],
    "scm_delivery": ["customer"],
    "scm_delivery_detail": ["scm_delivery", "item", "delivery_request_detail"],
    "delivery": ["customer"],
    "delivery_detail": ["delivery", "item"],
    "delivery_progress": ["purchase_order_detail", "delivery_detail"],
}
PROGRESS_KEYS = {
    "purchase_order_detail": ("FromSeq", "FromSerl"),
    "delivery_detail": ("ToSeq", "ToSerl"),
}


@dataclass
class Record:
    raw: tuple
    values: dict = field(default_factory=dict)
    errors: list = field(default_factory=list)
    missing: list = field(default_factory=list)

    @property
    def status(self):
        if self.errors:
            return "quarantine"
        return "pending" if self.missing else "valid"


def key(values, fields):
    return tuple(values.get(name) for name in fields)


def read_records(path, table):
    records = []
    for frame in iter_csv(path):
        for raw in frame.fillna("").itertuples(index=False, name=None):
            record = Record(raw)
            for name, value in zip(frame.columns, raw):
                try:
                    record.values[name] = parse_value(name, value)
                except ValueError as exc:
                    record.errors.append(f"{exc}:{name}")
            records.append(record)

    # Detect conflicts across the entire file, including malformed siblings.
    unique = [KEYS[table]]
    if table == "item":
        unique.append(("ItemNo",))
    for fields in unique:
        counts = Counter(key(r.values, fields) for r in records)
        for record in records:
            identity = key(record.values, fields)
            if None not in identity and counts[identity] > 1:
                record.errors.append("DUPLICATE_KEY:" + ",".join(fields))
    return records


def check_lineage(table, record, parents, index):
    v = record.values
    if table == "delivery_request_detail":
        upstream = parents["purchase_order_detail"]
        header = index["purchase_order"][(v["POSeq"],)]
        customer = parents["delivery_request"]["CustSeq"]
    elif table == "scm_delivery_detail":
        upstream = parents["delivery_request_detail"]
        header = index["delivery_request"][(v["DelvReqSeq"],)]
        customer = parents["scm_delivery"]["CustSeq"]
    elif table == "delivery_progress":
        upstream = parents["purchase_order_detail"]
        header = index["purchase_order"][(v["FromSeq"],)]
        customer = index["delivery"][(v["ToSeq"],)]["CustSeq"]
        v = parents["delivery_detail"]
        if record.values["Qty"] != v["Quantity"]:
            record.errors.append("PROGRESS_QUANTITY_MISMATCH")
    else:
        return

    if header["CustSeq"] != customer:
        record.errors.append("CUSTOMER_MISMATCH")
    if upstream["ItemSeq"] != v["ItemSeq"]:
        record.errors.append("ITEM_MISMATCH")
    if header["IsConfirmed"] is not True:
        record.errors.append("UNCONFIRMED_SOURCE")


def validate_table(table, records, index):
    groups = defaultdict(list)
    limits = {
        "delivery_request_detail": ("purchase_order_detail", ("POSeq", "POSerl"), "Quantity"),
        "scm_delivery_detail": ("delivery_request_detail", ("DelvReqSeq", "DelvReqSerl"), "Quantity"),
        "delivery_progress": ("purchase_order_detail", ("FromSeq", "FromSerl"), "Qty"),
    }
    for record in records:
        v = record.values
        if all(name in v for name in ("Amount", "Quantity", "Price")):
            expected = v["Quantity"] * v["Price"]
            if expected != v["Amount"]:
                record.errors.append(f"INVALID_AMOUNT:expected={expected}")
        if record.errors:
            continue
        parents = {}
        for parent in PARENTS.get(table, []):
            fields = PROGRESS_KEYS[parent] if table == "delivery_progress" else KEYS[parent]
            parent_key = key(v, fields)
            if parent_key not in index[parent]:
                record.missing.append(f"MISSING_REFERENCE:{parent}:{parent_key}")
            else:
                parents[parent] = index[parent][parent_key]
        if record.missing:
            continue
        check_lineage(table, record, parents, index)
        if record.errors:
            continue
        if table in limits:
            if table == "delivery_request_detail" and v["IsStopped"] is not False:
                continue
            _, fields, _ = limits[table]
            groups[key(v, fields)].append(record)

    # No arbitrary winner when the combined lines exceed their parent.
    for parent_key, lines in groups.items():
        parent, _, quantity = limits[table]
        reservation = table == "delivery_request_detail"
        if sum(line.values[quantity] for line in lines) > index[parent][parent_key]["Quantity"]:
            for line in lines:
                line.errors.append("OVER_REQUEST" if reservation else "OVER_DELIVERY")


def write_results(folder, table, records):
    counts = Counter()
    with (folder / f"{table}.csv").open("w", encoding="utf-8-sig", newline="") as clean, \
         (folder / f"{table}_issues.csv").open("w", encoding="utf-8-sig", newline="") as issues:
        valid = csv.writer(clean)
        rejected = csv.writer(issues)
        valid.writerow(target_columns(table))
        rejected.writerow(["source_record", "status", "reason", *columns(table)])
        for number, record in enumerate(records, 1):
            counts[record.status] += 1
            if record.status == "valid":
                valid.writerow(record.values.values())
            else:
                rejected.writerow([number, record.status,
                                   "|".join(record.errors + record.missing), *record.raw])
    return counts


def validate_snapshot(source: Path, output: Path):
    if source.resolve() == output.resolve():
        raise ValueError("Choose a separate output directory")
    if (output / "customer.csv").exists() and not (output / "customer_issues.csv").exists():
        raise ValueError("Refusing to overwrite a possible source export")
    output.mkdir(parents=True, exist_ok=True)
    totals = Counter()
    index = {}
    # Keep prior results untouched if any source file fails structural checks.
    with TemporaryDirectory(dir=output) as tmp, localcontext() as context:
        context.prec = 48
        for table in HEADERS:
            records = read_records(source / f"{table}.csv", table)
            validate_table(table, records, index)
            totals.update(write_results(Path(tmp), table, records))
            if any(table in parents for parents in PARENTS.values()):
                index[table] = {key(r.values, KEYS[table]): r.values
                                for r in records if r.status == "valid"}
        for path in Path(tmp).iterdir():
            path.replace(output / path.name)
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=RAW)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or RAW.parent / "processed" / args.source.resolve().name
    try:
        totals = validate_snapshot(args.source, output)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{output}: valid={totals['valid']} pending={totals['pending']} "
          f"quarantine={totals['quarantine']}")


if __name__ == "__main__":
    main()
