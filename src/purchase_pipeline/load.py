"""Load a validated full snapshot into PostgreSQL atomically."""
import argparse
import csv
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import psycopg
from psycopg.types.json import Jsonb

from .exports import HEADERS, RAW, columns
from .transform import target_columns
from .validate import KEYS

ISSUE_DDL = Path(__file__).resolve().parents[2] / "sql/create_load_issues.sql"


def load_issues(cur, path, table):
    counts = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["source_record", "status", "reason", *columns(table)]:
            raise ValueError(f"{path}: unexpected issue header")
        with cur.copy("COPY audit.load_issues FROM STDIN") as copy:
            for row in reader:
                number = int(row.pop("source_record"))
                status = row.pop("status")
                reason = row.pop("reason")
                copy.write_row((table, number, status, reason, Jsonb(row)))
                counts[status] += 1
    return counts


def copy_changes(cur, stage, stream, fields, since):
    """Include the lower boundary so equal-timestamp arrivals are not lost."""
    skipped = 0
    timestamp = fields.index("source_updated_at")
    with cur.copy(f"COPY {stage} FROM STDIN") as copy:
        for row in csv.reader(stream, strict=True):
            if len(row) != len(fields):
                raise ValueError(f"{stage}: unexpected field count")
            updated = datetime.fromisoformat(row[timestamp])
            if updated.tzinfo is None:
                raise ValueError(f"{stage}: missing timestamp offset")
            if updated < since:
                skipped += 1
                continue
            copy.write_row([value or None for value in row])
    return skipped


def refresh_candidates(cur, table, stage, keys):
    # Rebuild the key difference without deleting any business rows.
    pairs = ", ".join(f"'{k}', t.{k}" for k in keys)
    key_list = ", ".join(keys)
    cur.execute(f"""
        DELETE FROM audit.deletion_candidates c
        WHERE source_table = %s AND NOT EXISTS (
            SELECT FROM core.{table} t LEFT JOIN {stage} s USING ({key_list})
            WHERE s.{keys[0]} IS NULL AND jsonb_build_object({pairs}) = c.source_key
        )
    """, (table,))
    cur.execute(f"""
        INSERT INTO audit.deletion_candidates (source_table, source_key)
        SELECT %s, jsonb_build_object({pairs})
        FROM core.{table} t LEFT JOIN {stage} s USING ({key_list})
        WHERE s.{keys[0]} IS NULL
        ON CONFLICT DO NOTHING
    """, (table,))


def merge_table(cur, folder, table, since=None, check_deletions=False):
    # All SQL identifiers come from the fixed export contract, never the CSV.
    fields = target_columns(table)
    mapping = dict(zip(columns(table), fields))
    keys = [mapping[k] for k in KEYS[table]]
    names = ", ".join(fields)
    key_list = ", ".join(keys)
    assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in fields if c not in keys)
    changed = " OR ".join(f"s.{c} IS DISTINCT FROM t.{c}" for c in fields if c not in keys)
    stage = f"stage_{table}"
    cur.execute(f"CREATE TEMP TABLE {stage} ON COMMIT DROP AS "
                f"SELECT {names} FROM core.{table} WITH NO DATA")
    path = folder / f"{table}.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        if next(csv.reader(stream), None) != fields:
            raise ValueError(f"{path}: unexpected column names or order")
        filtered = 0
        if since is None:
            with cur.copy(f"COPY {stage} FROM STDIN WITH (FORMAT csv)") as copy:
                while block := stream.read(1024 * 1024):
                    copy.write(block)
        else:
            filtered = copy_changes(cur, stage, stream, fields, since)

    if check_deletions:
        refresh_candidates(cur, table, stage, keys)

    # Never pick an arbitrary winner for two versions with identical timestamps.
    cur.execute(f"""
        WITH conflicts AS (
            SELECT to_jsonb(s) AS incoming, to_jsonb(t) AS existing,
                   row_number() OVER (ORDER BY {key_list}) AS n
            FROM {stage} s JOIN core.{table} t USING ({key_list})
            WHERE s.source_updated_at = t.source_updated_at AND ({changed})
        )
        INSERT INTO audit.load_issues
        SELECT %s, -n, 'quarantine', 'VERSION_CONFLICT',
               jsonb_build_object('incoming', incoming, 'existing', existing)
        FROM conflicts
    """, (table,))
    conflicts = cur.rowcount
    cur.execute(f"SELECT count(*) FROM {stage}")
    total = cur.fetchone()[0]
    cur.execute(f"""
        INSERT INTO core.{table} AS target ({names})
        SELECT {names} FROM {stage}
        ON CONFLICT ({key_list}) DO UPDATE
        SET {assignments}, loaded_at = CURRENT_TIMESTAMP
        WHERE EXCLUDED.source_updated_at > target.source_updated_at
    """)
    written = cur.rowcount
    cur.execute(f"""
        INSERT INTO audit.load_watermark AS w (source_table, high_watermark)
        SELECT %s, MAX(source_updated_at) FROM {stage}
        HAVING COUNT(*) > 0
        ON CONFLICT (source_table) DO UPDATE
        SET high_watermark = EXCLUDED.high_watermark
        WHERE EXCLUDED.high_watermark > w.high_watermark
    """, (table,))
    cur.execute(f"DROP TABLE pg_temp.{stage}")
    return Counter(written=written, skipped=total - written - conflicts, quarantine=conflicts, filtered=filtered)


def load_snapshot(conn, folder: Path, *, incremental=False, lookback_hours=48,
                  check_deletions=False):
    if incremental and check_deletions:
        raise ValueError("Deletion checks require a complete snapshot")
    if not 0 <= lookback_hours <= 87600:
        raise ValueError("lookback_hours must be between 0 and 87600")
    totals = Counter()
    with conn.transaction(), conn.cursor() as cur:
        # Serialize snapshot writers, including replacement of the current issue set.
        cur.execute("SELECT pg_advisory_xact_lock(721405)")
        cur.execute(ISSUE_DDL.read_text(encoding="utf-8"))
        windows = {}
        if incremental:
            cur.execute("SELECT EXISTS (SELECT FROM audit.load_issues)")
            if not cur.fetchone()[0]:
                cur.execute("SELECT source_table, high_watermark FROM audit.load_watermark")
                windows = {name: stamp - timedelta(hours=lookback_hours)
                           for name, stamp in cur.fetchall()}
        cur.execute("DELETE FROM audit.load_issues")
        for table in HEADERS:
            totals.update(load_issues(cur, folder / f"{table}_issues.csv", table))
        # Recheck all source rows after unresolved issues, even outside the window.
        if totals["pending"] or totals["quarantine"]:
            windows.clear()
        for table in HEADERS:
            totals.update(merge_table(cur, folder, table, windows.get(table), check_deletions))
        if check_deletions and (totals["pending"] or totals["quarantine"]):
            raise ValueError("Cannot compare keys with unresolved input or version conflicts")
        cur.execute("SELECT count(*) FROM audit.deletion_candidates")
        totals["deletion_candidates"] = cur.fetchone()[0]
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=RAW.parent / "processed/raw")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--incremental", action="store_true")
    mode.add_argument("--check-deletions", action="store_true",
                      help="Compare all keys using a confirmed complete snapshot")
    parser.add_argument("--lookback-hours", type=int, default=48)
    args = parser.parse_args()
    try:
        with psycopg.connect(dbname="purchase_pipeline", user="pipeline_user",
                             host="localhost", connect_timeout=5) as conn:
            totals = load_snapshot(conn, args.folder, incremental=args.incremental,
                                   lookback_hours=args.lookback_hours,
                                   check_deletions=args.check_deletions)
    except (OSError, ValueError, csv.Error, psycopg.Error) as exc:
        parser.error(str(exc))
    metrics = ("written", "skipped", "filtered", "pending", "quarantine", "deletion_candidates")
    print(" ".join(f"{key}={totals[key]}" for key in metrics))


if __name__ == "__main__":
    main()
