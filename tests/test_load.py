"""Opt-in tests for an empty project database. All writes are rolled back."""
import csv
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg

from purchase_pipeline.generate_data import generate_exports
from purchase_pipeline.load import load_snapshot
from purchase_pipeline.validate import validate_snapshot


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "set RUN_DB_TESTS=1 for PostgreSQL")
class LoadTests(unittest.TestCase):
    def setUp(self):
        self.conn = psycopg.connect(dbname="purchase_pipeline")
        self.addCleanup(self.conn.close)
        self.addCleanup(self.conn.rollback)
        self.conn.execute("SET LOCAL ROLE pipeline_user")
        if self.conn.execute("SELECT EXISTS(SELECT FROM core.customer)").fetchone()[0]:
            self.skipTest("use an empty test database")
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source"
        self.folder = Path(temp.name) / "validated"
        generate_exports(self.source, orders=5)
        self.expected = validate_snapshot(self.source, self.folder)

    def test_replay_and_versions(self):
        total = self.expected["valid"]
        self.assertEqual(load_snapshot(self.conn, self.folder)["written"], total)
        self.assertEqual(load_snapshot(self.conn, self.folder)["skipped"], total)
        path = self.folder / "customer.csv"
        with path.open(encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        for stamp, metric in [(None, "quarantine"), ("2020-01-01 01:00:00+09", "skipped"),
                              ("2030-01-01 01:00:00+09", "written")]:
            rows[0]["cust_name"] = "변경상사"
            if stamp:
                rows[0]["source_updated_at"] = stamp
            with path.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=rows[0])
                writer.writeheader()
                writer.writerows(rows)
            result = load_snapshot(self.conn, self.folder)
            self.assertEqual(result[metric], total if metric == "skipped" else 1)
            name = self.conn.execute("SELECT cust_name FROM core.customer WHERE cust_seq=1").fetchone()[0]
            self.assertEqual(name == "변경상사", metric == "written")

    def test_rollback_and_issues(self):
        generate_exports(self.source, orders=5, errors=True)
        expected = validate_snapshot(self.source, self.folder)
        last = self.folder / "delivery_progress.csv"
        original = last.read_bytes()
        last.write_text("wrong header")
        with self.assertRaises(ValueError):
            load_snapshot(self.conn, self.folder)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM core.customer").fetchone()[0], 0)
        last.write_bytes(original)
        result = load_snapshot(self.conn, self.folder)
        self.assertEqual(result["written"], expected["valid"])
        issues = dict(self.conn.execute("SELECT status, count(*) FROM audit.load_issues GROUP BY status"))
        self.assertEqual(issues, {k: expected[k] for k in ("pending", "quarantine")})
