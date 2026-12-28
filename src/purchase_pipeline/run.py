"""Run validation, loading and publication with a durable audit trail."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from psycopg.types.json import Jsonb

from .exports import RAW
from .generate_data import generate_exports
from .load import load_snapshot
from .validate import validate_snapshot

RUN_DDL = Path(__file__).resolve().parents[2] / "sql/create_runs.sql"


def run_pipeline(conn, source: Path, *, incremental=False):
    """Use an idle autocommit connection so failures outlive rolled-back data."""
    if not conn.autocommit:
        raise ValueError("An autocommit connection is required")
    conn.execute(RUN_DDL.read_text(encoding="utf-8"))
    run_id = conn.execute("""
        INSERT INTO audit.pipeline_runs (source_name, stage, status)
        VALUES (%s, 'validate', 'running') RETURNING run_id
    """, (source.name,)).fetchone()[0]
    metrics = {}
    stage = "validate"

    def record(status, error=None):
        conn.execute("""
            UPDATE audit.pipeline_runs SET stage=%s, status=%s, metrics=%s,
                error_type=%s, finished_at=CASE WHEN %s THEN clock_timestamp() END
            WHERE run_id=%s
        """, (stage, status, Jsonb(metrics), error, status != "running", run_id))

    try:
        with TemporaryDirectory() as tmp:
            metrics["validation"] = dict(validate_snapshot(source, Path(tmp)))
            stage = "load"
            record("running")
            with conn.transaction():
                counts = load_snapshot(conn, Path(tmp), incremental=incremental)
                metrics["load"] = dict(counts)
                stage = "reconcile"
                metrics["review_lines"] = conn.execute("""
                    SELECT COUNT(*) FROM audit.reconcile_deliveries('infinity', interval '0')
                    WHERE review_required
                """).fetchone()[0]
                blocked = any(counts[k] for k in ("pending", "quarantine", "deletion_candidates"))
                if blocked or metrics["review_lines"]:
                    status = "blocked"
                else:
                    stage = "publish"
                    conn.execute("SELECT mart.refresh()")
                    status = "succeeded"
                record(status)
    except Exception as exc:
        # Do not retain database errors containing raw customer values.
        metrics.pop("load", None)
        record("failed", type(exc).__name__)
        raise
    return dict(run_id=run_id, status=status, stage=stage, metrics=metrics)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--source", type=Path, default=RAW)
    inputs.add_argument("--demo", action="store_true", help="Use temporary synthetic exports")
    parser.add_argument("--incremental", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        source = args.source
        if args.demo:
            source = Path(tmp) / "demo"
            generate_exports(source)
        with psycopg.connect(dbname="purchase_pipeline", user="pipeline_user",
                             autocommit=True, connect_timeout=5) as conn:
            result = run_pipeline(conn, source, incremental=args.incremental)
    print(json.dumps(result))
    if result["status"] == "blocked":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
