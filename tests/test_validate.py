import csv
import unittest
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from purchase_pipeline.generate_data import generate_exports
from purchase_pipeline.transform import parse_value
from purchase_pipeline.validate import validate_snapshot


class TransformTests(unittest.TestCase):
    def test_source_values(self):
        self.assertIsNone(parse_value("IsConfirmed", ""))
        self.assertIs(parse_value("IsConfirmed", "0"), False)
        self.assertEqual(parse_value("ItemNo", "000001"), "000001")
        stamp = parse_value("LastDateTime", "2026-01-01 09:00:00")
        self.assertEqual(stamp.isoformat(), "2026-01-01T09:00:00+09:00")
        self.assertEqual(parse_value("Price", "99999999999999.99999"),
                         Decimal("99999999999999.99999"))

    def test_reject_invalid_input(self):
        for name, value in [("Price", "NaN"), ("Quantity", "0"), ("IsActive", ""),
                            ("IsConfirmed", "2"), ("PODate", "2026-02-29"),
                            ("CustSeq", "2147483648"), ("Amount", "1.00000000001")]:
            with self.subTest(field=name), self.assertRaises(ValueError):
                parse_value(name, value)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        self.output = Path(temp.name) / "output"
        generate_exports(self.source, orders=5)

    def read(self, name):
        with (self.output / f"{name}.csv").open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def change_first(self, table, **changes):
        path = self.source / f"{table}.csv"
        with path.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        rows[0].update(changes)
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)

    def test_clean_snapshot_and_retry(self):
        self.change_first("purchase_order", CustSeq="222")
        result = validate_snapshot(self.source, self.output)
        self.assertGreater(result["pending"], 0)
        self.assertEqual(self.read("purchase_order_issues")[0]["status"], "pending")
        generate_exports(self.source, orders=5)
        result = validate_snapshot(self.source, self.output)
        self.assertEqual(set(result), {"valid"})
        self.assertEqual(self.read("purchase_order_issues"), [])
        self.assertEqual(self.read("item")[0]["item_no"], "000001")
        self.assertEqual(len(self.read("purchase_order")), 5)

    def test_both_conflicting_rows_quarantined(self):
        generate_exports(self.source, orders=5, errors=True)
        result = validate_snapshot(self.source, self.output)
        self.assertEqual(result["quarantine"], 3)
        conflicts = [r for r in self.read("delivery_progress_issues")
                     if r["status"] == "quarantine"]
        self.assertEqual(len(conflicts), 2)
        self.assertEqual(len({r["ToSeq"] for r in conflicts}), 1)
        self.assertNotIn(conflicts[0]["ToSeq"], {r["to_seq"] for r in self.read("delivery_progress")})
        issue = self.read("purchase_order_detail_issues")[0]
        self.assertIn("INVALID_AMOUNT:expected=", issue["reason"])

    def test_over_request(self):
        self.change_first("delivery_request_detail", Quantity="9999", Price="1", Amount="9999")
        validate_snapshot(self.source, self.output)
        issues = self.read("delivery_request_detail_issues")
        self.assertEqual([r["reason"] for r in issues], ["OVER_REQUEST"] * 2)

    def test_bad_header_does_not_replace_previous_results(self):
        validate_snapshot(self.source, self.output)
        before = self.read("customer")
        self.change_first("customer", CustName="다른상호")
        (self.source / "delivery_progress.csv").write_text("bad header")
        with self.assertRaises(ValueError):
            validate_snapshot(self.source, self.output)
        self.assertEqual(self.read("customer"), before)
