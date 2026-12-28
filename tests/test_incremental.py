"""Integration tests for a disposable or default clean development snapshot."""
import csv
import os
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg

from purchase_pipeline.generate_data import generate_exports
from purchase_pipeline.load import load_snapshot
from purchase_pipeline.validate import validate_snapshot


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "set RUN_DB_TESTS=1 for PostgreSQL")
class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect(dbname="purchase_pipeline")
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        self.db.execute("SET LOCAL ROLE pipeline_user")
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "validated"
        source = Path(tmp.name) / "source"
        generate_exports(source)
        validate_snapshot(source, self.folder)
        load_snapshot(self.db, self.folder)
        self.csv = self.folder / "customer.csv"
        self.mark = self.watermark()

    def watermark(self):
        return self.db.execute("""
            SELECT high_watermark FROM audit.load_watermark WHERE source_table='customer'
        """).fetchone()[0]

    def append(self, seq, stamp):
        with self.csv.open("a", encoding="utf-8", newline="") as file:
            csv.writer(file).writerow([seq, "테스트", 1, stamp.isoformat()])

    def test_window_boundary_and_recovery(self):
        self.append(80001, self.mark)
        self.append(80002, self.mark - timedelta(hours=48))
        self.append(80003, self.mark - timedelta(hours=49))
        self.append(80004, self.mark + timedelta(hours=1))
        result = load_snapshot(self.db, self.folder, incremental=True)
        self.assertEqual(result["written"], 3)
        self.assertGreater(result["filtered"], 0)
        self.assertEqual(self.watermark(), self.mark + timedelta(hours=1))
        self.assertEqual(load_snapshot(self.db, self.folder, incremental=True)["written"], 0)
        self.assertEqual(load_snapshot(self.db, self.folder)["written"], 1)

    def test_atomic_checkpoint(self):
        self.append(80001, self.mark + timedelta(days=1))
        (self.folder / "delivery_progress.csv").write_text("bad header")
        with self.assertRaises(ValueError):
            load_snapshot(self.db, self.folder, incremental=True)
        self.assertEqual(self.watermark(), self.mark)
        self.assertFalse(self.db.execute("SELECT 1 FROM core.customer WHERE cust_seq=80001").fetchone())

    def test_missing_key_requires_full_comparison(self):
        original = self.csv.read_bytes()
        self.append(80001, self.mark)
        load_snapshot(self.db, self.folder)
        self.csv.write_bytes(original)
        query = """SELECT count(*) FROM audit.deletion_candidates
                   WHERE source_table='customer' AND source_key='{"cust_seq":80001}'"""
        load_snapshot(self.db, self.folder, incremental=True)
        self.assertEqual(self.db.execute(query).fetchone()[0], 0)
        load_snapshot(self.db, self.folder, check_deletions=True)
        self.assertEqual(self.db.execute(query).fetchone()[0], 1)
        self.assertTrue(self.db.execute("SELECT 1 FROM core.customer WHERE cust_seq=80001").fetchone())
        self.append(80001, self.mark)
        load_snapshot(self.db, self.folder, check_deletions=True)
        self.assertEqual(self.db.execute(query).fetchone()[0], 0)

    def test_invalid_snapshot_cannot_infer_deletions(self):
        with (self.folder / "customer_issues.csv").open("a", encoding="utf-8") as file:
            file.write("1,pending,missing,1,example,2,2025-01-01\n")
        with self.assertRaisesRegex(ValueError, "unresolved"):
            load_snapshot(self.db, self.folder, check_deletions=True)
