"""Rollback-only checks against the loaded, clean default snapshot."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg

from purchase_pipeline.generate_data import generate_exports
from purchase_pipeline.load import load_snapshot
from purchase_pipeline.validate import validate_snapshot


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "set RUN_DB_TESTS=1 for PostgreSQL")
class MartTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect(dbname="purchase_pipeline")
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        self.db.execute("SET LOCAL ROLE pipeline_user")
        if not self.one("SELECT EXISTS (SELECT FROM core.purchase_order)")[0]:
            with TemporaryDirectory() as tmp:
                raw = Path(tmp) / "raw"
                validated = Path(tmp) / "validated"
                generate_exports(raw)
                validate_snapshot(raw, validated)
                load_snapshot(self.db, validated)
        sql = Path(__file__).resolve().parents[1] / "sql"
        self.db.execute((sql / "create_mart.sql").read_text())
        self.db.execute("SELECT mart.refresh()")

    def one(self, query):
        return self.db.execute(query).fetchone()

    def test_grain_and_replay(self):
        self.db.execute("SELECT mart.refresh()")
        for source, fact in [("purchase_order_detail", "fact_purchase"),
                             ("delivery_detail", "fact_delivery")]:
            totals = "SELECT count(*), sum(quantity), sum(amount) FROM "
            self.assertEqual(self.one(totals + "core." + source), self.one(totals + "mart." + fact))
        self.assertEqual(self.one("SELECT sum(order_lines), sum(purchase_amount) FROM mart.monthly_procurement"),
                         self.one("""SELECT count(*),sum(amount) FROM core.purchase_order
                                     JOIN core.purchase_order_detail USING(po_seq)
                                     WHERE is_confirmed AND NOT is_stopped"""))
        self.assertEqual(self.one("SELECT sum(delivered_qty) FROM mart.order_fulfillment"),
                         self.one("SELECT sum(quantity) FROM core.delivery_detail"))

    def test_customer_rename(self):
        cust, boundary = self.one("""
            SELECT cust_seq, max(po_date) FROM core.purchase_order GROUP BY cust_seq
            HAVING min(po_date) < max(po_date) ORDER BY cust_seq LIMIT 1
        """)
        self.db.execute("""
            UPDATE core.customer SET cust_name='이력테스트',
            source_updated_at=%s::date::timestamp AT TIME ZONE 'Asia/Seoul'
            WHERE cust_seq=%s
        """, (boundary, cust))
        self.db.execute("SELECT mart.refresh()")
        self.db.execute("SELECT mart.refresh()")
        result = self.db.execute("""
            SELECT count(DISTINCT customer_sk),
                   bool_and((cust_name='이력테스트') = (po_date >= %s))
            FROM mart.fact_purchase JOIN mart.dim_customer USING(customer_sk)
            WHERE cust_seq=%s
        """, (boundary, cust)).fetchone()
        self.assertEqual(result, (2, True))

    def test_block_unlinked_delivery(self):
        count = self.one("SELECT count(*) FROM mart.fact_delivery")
        self.db.execute("""DELETE FROM core.delivery_progress WHERE (to_seq,to_serl) =
                           (SELECT to_seq,to_serl FROM core.delivery_progress LIMIT 1)""")
        with self.assertRaisesRegex(psycopg.errors.RaiseException, "refresh blocked"):
            with self.db.transaction():
                self.db.execute("SELECT mart.refresh()")
        self.assertEqual(count, self.one("SELECT count(*) FROM mart.fact_delivery"))
