import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg

from purchase_pipeline.generate_data import generate_exports
from purchase_pipeline.run import run_pipeline


@unittest.skipUnless(os.getenv("RUN_DB_TESTS") == "1", "requires an isolated database")
class PipelineTests(unittest.TestCase):
    def test_publish_block_failure_recovery(self):
        with psycopg.connect(dbname="purchase_pipeline", autocommit=True) as conn, \
                conn.transaction(force_rollback=True), TemporaryDirectory() as tmp:
            conn.execute("SET LOCAL ROLE pipeline_user")
            source = Path(tmp) / "test_batch"
            generate_exports(source, orders=10)
            result = run_pipeline(conn, source)
            self.assertEqual(result["status"], "succeeded")
            query = "SELECT COUNT(*), SUM(amount) FROM mart.fact_purchase"
            original = conn.execute(query).fetchone()
            self.assertGreater(original[0], 0)

            generate_exports(source, orders=10, errors=True)
            blocked = run_pipeline(conn, source)
            self.assertEqual(blocked["status"], "blocked")
            self.assertEqual(conn.execute(query).fetchone(), original)

            (source / "delivery.csv").write_text("broken header")
            with self.assertRaises(ValueError):
                run_pipeline(conn, source)
            failed = conn.execute("""
                SELECT stage, error_type FROM audit.pipeline_runs
                WHERE status='failed' ORDER BY run_id DESC LIMIT 1
            """).fetchone()
            self.assertEqual(failed, ("validate", "ValueError"))
            generate_exports(source, orders=10)
            retry = run_pipeline(conn, source, incremental=True)
            self.assertEqual(retry["status"], "succeeded")
            self.assertEqual(retry["metrics"]["load"]["written"], 0)
