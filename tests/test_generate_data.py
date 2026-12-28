import csv
import unittest
from collections import Counter
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from purchase_pipeline.generate_data import generate_exports


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        generate_exports(self.path, orders=20)

    def rows(self, table):
        with (self.path / f"{table}.csv").open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def test_reproducible(self):
        original = {p: p.read_bytes() for p in self.path.glob("*.csv")}
        self.assertEqual(len(original), 11)
        generate_exports(self.path, orders=20)
        for path, data in original.items():
            self.assertEqual(data, path.read_bytes())

    def test_quantities(self):
        orders = {r["POSeq"]: r for r in self.rows("purchase_order")}
        lines = {(r["POSeq"], r["POSerl"]): r for r in self.rows("purchase_order_detail")}
        requests = {}
        reserved = Counter()
        for r in self.rows("delivery_request_detail"):
            key = r["POSeq"], r["POSerl"]
            self.assertEqual(orders[key[0]]["IsConfirmed"], "1")
            self.assertEqual(lines[key]["IsStopped"], "0")
            self.assertEqual(lines[key]["ItemSeq"], r["ItemSeq"])
            requests[r["DelvReqSeq"]] = key
            reserved[key] += int(r["Quantity"])
        for key, qty in reserved.items():
            self.assertLessEqual(qty, int(lines[key]["Quantity"]))

        scm, erp = Counter(), Counter()
        for r in self.rows("scm_delivery_detail"):
            scm[requests[r["DelvReqSeq"]]] += int(r["Quantity"])
        details = {(r["DelvSeq"], r["DelvSerl"]): r for r in self.rows("delivery_detail")}
        progress = self.rows("delivery_progress")
        self.assertEqual(len(progress), len(details))
        for r in progress:
            detail = details[r["ToSeq"], r["ToSerl"]]
            self.assertEqual(r["Qty"], detail["Quantity"])
            erp[r["FromSeq"], r["FromSerl"]] += int(r["Qty"])
        self.assertEqual(scm, erp)

    def test_errors_are_localized(self):
        original = {p.stem: self.rows(p.stem) for p in self.path.glob("*.csv")}
        generate_exports(self.path, orders=20, errors=True)
        changed = {t for t in original if original[t] != self.rows(t)}
        self.assertEqual(changed, {"purchase_order_detail", "delivery", "delivery_detail",
                                   "delivery_progress"})
        first = self.rows("purchase_order_detail")[0]
        self.assertEqual(Decimal(first["Amount"]) - Decimal(first["Price"]) * int(first["Quantity"]), 1)
        self.assertEqual(len(self.rows("delivery")), len(original["delivery"]) - 1)
        targets = Counter((r["ToSeq"], r["ToSerl"]) for r in self.rows("delivery_progress"))
        self.assertEqual(list(targets.values()).count(2), 1)
