"""PostgreSQL reconciliation scenarios isolated by transaction rollback."""
import os
import unittest
from pathlib import Path

import psycopg


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "set RUN_DB_TESTS=1 for PostgreSQL")
class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.db = psycopg.connect(dbname="purchase_pipeline")
        self.addCleanup(self.db.close)
        self.addCleanup(self.db.rollback)
        self.db.execute("SET LOCAL ROLE pipeline_user")
        sql = Path(__file__).resolve().parents[1] / "sql"
        self.db.execute((sql / "create_load_issues.sql").read_text())
        self.db.execute((sql / "reconcile.sql").read_text())
        self.db.execute("""
            INSERT INTO core.customer (cust_seq,cust_name,source_updated_at)
            VALUES (-1,'test',now());
            INSERT INTO core.item (item_seq,item_no,item_name,is_active,source_updated_at)
            VALUES (-1,'test-reconcile','test',true,now());
            INSERT INTO core.purchase_order (po_seq,cust_seq,po_date,source_updated_at)
            VALUES (-1,-1,current_date,now());
            INSERT INTO core.purchase_order_detail
                (po_seq,po_serl,item_seq,quantity,price,amount,source_updated_at)
            VALUES (-1,1,-1,10,2,20,now());
            INSERT INTO core.delivery_request (delv_req_seq,cust_seq,delv_req_date,source_updated_at)
            VALUES (-1,-1,current_date,now());
            INSERT INTO core.delivery_request_detail
                (delv_req_seq,delv_req_serl,item_seq,price,quantity,amount,po_seq,po_serl,source_updated_at)
            VALUES (-1,1,-1,2,10,20,-1,1,now());
            INSERT INTO core.scm_delivery (delv_seq,delv_date,cust_seq,source_updated_at)
            VALUES (-1,current_date,-1,now());
            INSERT INTO core.scm_delivery_detail
                (delv_seq,delv_serl,item_seq,price,quantity,amount,delv_req_seq,delv_req_serl,source_updated_at)
            VALUES (-1,1,-1,2,6,12,-1,1,now()), (-1,2,-1,2,4,8,-1,1,now());
        """)

    def result(self):
        return self.db.execute("""
            SELECT status, qty_delta, amount_delta FROM audit.reconcile_deliveries(
                now() + interval '48 hours') WHERE po_seq=-1
        """).fetchone()

    def test_delivery_lifecycle(self):
        status = self.db.execute(
            "SELECT status FROM audit.reconcile_deliveries() WHERE po_seq=-1"
        ).fetchone()[0]
        self.assertEqual(status, "PENDING")
        self.assertEqual(self.result(), ("SCM_ONLY", 10, 20))
        self.db.execute("""
            INSERT INTO core.delivery (delv_seq,delv_date,cust_seq,source_updated_at)
            VALUES (-2,current_date,-1,now());
            INSERT INTO core.delivery_detail
                (delv_seq,delv_serl,item_seq,price,quantity,amount,source_updated_at)
            VALUES (-2,1,-1,2,6,12,now()), (-2,2,-1,2,4,8,now());
            INSERT INTO core.delivery_progress (from_seq,from_serl,to_seq,to_serl,qty,source_updated_at)
            VALUES (-1,1,-2,1,6,now());
        """)
        self.assertEqual(self.result(), ("QUANTITY_MISMATCH", 4, 8))
        reason = self.db.execute(
            "SELECT reason FROM audit.erp_progress_issues WHERE delv_seq=-2"
        ).fetchone()[0]
        self.assertEqual(reason, "MISSING_PROGRESS")
        self.db.execute("""
            INSERT INTO core.delivery_progress (from_seq,from_serl,to_seq,to_serl,qty,source_updated_at)
            VALUES (-1,1,-2,2,3,now())
        """)
        self.assertEqual(self.result()[0], "INVALID_PROGRESS")
        self.db.execute("UPDATE core.delivery_progress SET qty=4 WHERE to_seq=-2 AND to_serl=2")
        self.assertEqual(self.result(), ("MATCH", 0, 0))
        self.db.execute("UPDATE core.delivery_detail SET price=3, amount=12 WHERE delv_seq=-2 AND delv_serl=2")
        self.assertEqual(self.result(), ("AMOUNT_MISMATCH", 0, -4))
        self.db.execute("DELETE FROM core.scm_delivery_detail WHERE delv_seq=-1")
        self.assertEqual(self.result(), ("ERP_ONLY", -10, -24))
        self.db.execute("DELETE FROM core.delivery_progress WHERE to_seq=-2")
        self.assertEqual(self.result()[0], "NO_DELIVERY")
        self.assertTrue(self.db.execute(
            "SELECT review_required FROM audit.reconcile_deliveries() WHERE po_seq=-1"
        ).fetchone()[0])
