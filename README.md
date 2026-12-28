# ERP & SCM Purchase Data Pipeline

When a supplier reports two deliveries of 300 units but the ERP shows only one, is the second record late, missing, or a duplicate? This project uses synthetic procurement data to investigate discrepancies across ERP and SCM systems.

**Status** — The generator, CSV extractor, and [PostgreSQL schema](docs/data_model.md) are implemented. Snapshot validation and transactional PostgreSQL loading are available. [Delivery reconciliation](sql/reconcile.sql) compares SCM and ERP quantities and amounts by purchase order line.

## Workflow

1. Generate separate ERP and SCM CSV exports with split deliveries, delayed records, and deliberate errors.
2. Read the exports with pandas. Preserve source amounts, compare them with calculated totals, and isolate invalid records with reasons.
3. Load PostgreSQL tables with psycopg. Preserve source identifiers so retries and incremental loads do not double-count deliveries.
4. Reconcile SCM and ERP deliveries by order line at a common cutoff. Track pending discrepancies and recheck them after late arrivals.
5. Publish a procurement data mart after reconciliation passes.

## Run the demo with Docker Compose

Use Docker Compose v2 and Bash from the repository root. Create local credentials once in a fresh checkout. Keep the same credentials while reusing the database volume.

```bash
if [ ! -e .env ]; then
  (umask 077 && printf 'POSTGRES_PASSWORD=%s\nPIPELINE_PASSWORD=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 24)" > .env)
fi
docker compose up -d --wait db
docker compose build pipeline
docker compose run --rm pipeline
docker compose run --rm pipeline python -m purchase_pipeline.run --demo --incremental
docker compose exec db psql -U pipeline_user -d purchase_pipeline -c 'SELECT * FROM audit.run_history ORDER BY run_id DESC LIMIT 5'
docker compose down
```

The initial demo writes 4,423 rows. A replay writes zero. The database has no published host port. Compose retains its volume, and initialization scripts run only on a new volume. Use a separate Compose project for tests so the demo stays intact.

```bash
docker compose -p purchase-tests --profile test build tests
docker compose -p purchase-tests --profile test run --rm tests
docker compose -p purchase-tests down
```

[GitHub Actions](.github/workflows/ci.yml) builds both targets, runs pytest against an empty PostgreSQL 14 database, and checks the incremental replay. The CI job removes its temporary volume after each run.

## Monitor and recover runs

The [runner](src/purchase_pipeline/run.py) validates temporary exports, loads the accepted rows, reconciles the two systems and refreshes the mart. For a local installation, initialize the core, audit and mart objects below and configure libpq credentials. Use `PGHOST=localhost PYTHONPATH=src python -m purchase_pipeline.run --source data/raw` to process an existing full export.

| Status | Meaning and recovery |
| --- | --- |
| running | Check elapsed time and the worker before retrying. A terminated process can leave this status behind. |
| succeeded | Load and publication committed together. |
| blocked | Accepted rows and issues were committed. The previous mart remains available. Inspect audit.load_issues, audit.deletion_candidates and the reconciliation reports, correct the inputs and rerun. Exit code 2. |
| failed | The run failed validation or rolled back its database changes. Inspect the stage and error type, correct the cause and rerun. |

The history view records stage, duration and counts without copying source payloads. Use the runner to capture run history. Standalone load and SQL commands do not create run records.

## Local setup

The development environment uses Ubuntu 22.04, Python 3.10.12, and pandas 2.3.3. Start with Python 3.10 and its `venv` module installed. Run these commands in Bash from the repository root.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Verify the environment.

```bash
python -m pip check
python -c "import sys, pandas; print(sys.executable, pandas.__version__)"
```

The interpreter path should end in `.venv/bin/python`, and pandas should report `2.3.3`. In a new terminal, run `source .venv/bin/activate` again from the repository root.

## Project layout

See the [ERP and SCM entity relationship diagrams](docs/erd.md) for the proposed schema.

| Path | Purpose |
| --- | --- |
| `src/purchase_pipeline/` | Python package for pipeline code |
| `data/raw/` | Original CSV inputs |
| `data/processed/` | Outputs derived from the original files |
| `sql/` | Database schema and reporting queries |
| `tests/` | Automated tests |
| `requirements.txt` | Pinned Python dependencies |

## Inspect the exports

Generate the CSV files first. These commands run locally without PostgreSQL.

```bash
PYTHONPATH=src python -m purchase_pipeline.extract data/raw/item.csv
PYTHONPATH=src python -m purchase_pipeline.extract data/raw --chunk-size 10000
PYTHONPATH=src python -m purchase_pipeline.extract data/errors
```

The single-file command shows sample rows, types, memory use, and missing counts. The directory command checks all 11 expected files in batches. With the default seed, expect 4,423 rows in the clean set and 4,421 in the error set. Both should pass extraction because the injected errors concern business rules.

Use `extract_csv(path)` for a full pandas DataFrame or `iter_csv(path, chunk_size)` for streaming. Each filename selects a strict header contract. The reader rejects missing or reordered columns and malformed record widths. It preserves nonempty fields as strings, including leading zeros, exact decimal text and literal NA. Only empty fields become missing values.

## Validate a snapshot

```bash
PYTHONPATH=src python -m purchase_pipeline.validate data/raw
PYTHONPATH=src python -m purchase_pipeline.validate data/errors
```

Each run expects all 11 source files. It writes normalized CSVs and per-table `*_issues.csv` reports to `data/processed/<source directory name>/`. Each issue includes the original row, its one-based data record number, status, and reason. A structural error stops the run before publishing new results.

| Default input | Valid | Pending | Quarantine |
| --- | ---: | ---: | ---: |
| raw | 4,423 | 0 | 0 |
| errors | 4,410 | 8 | 3 |

The validator parses Korean local timestamps and uses exact decimals. It checks duplicate keys, foreign references, amounts, item and customer consistency, and group quantity limits. Invalid rows and both sides of a key conflict go to quarantine. Rows missing a validated parent remain pending until the next full run. Current stop flags alone cannot establish when historical shipments were created.

The injected missing ERP delivery requires a separate cross-system comparison. Validating a snapshot does not certify that both systems agree. Validation keeps parent indexes and the current table in memory.

## Create the core tables

Use PostgreSQL 14 with an existing UTF-8 database named `purchase_pipeline` and an empty `core` schema owned by `pipeline_user`. Run once from the repository root.

```bash
psql -X -h localhost -U pipeline_user -d purchase_pipeline --single-transaction -f sql/create_core.sql
```

The script stops on error and runs all 11 files in dependency order. The transaction rolls back on failure. Existing tables are never dropped.

## Generate synthetic exports

Run from the repository root with the virtual environment active.

```bash
PYTHONPATH=src python -m purchase_pipeline.generate_data
PYTHONPATH=src python -m purchase_pipeline.generate_data --errors
PYTHONPATH=src python -m purchase_pipeline.generate_data --orders 10000 --seed 42 --output /tmp/purchase-benchmark
PYTHONPATH=src python -m unittest discover -s tests -v
```

Each run replaces 11 UTF-8 BOM CSVs in its output folder. The default generates 100 orders in `data/raw/`. The error run writes to `data/errors/`. Keep the seed and order count identical when comparing them. The error run increases one order line amount by 1, omits one ERP delivery with its detail and progress, and assigns another delivery detail to two order lines.

The generator streams orders with 2–4 lines and uses one line per reservation or shipment document. It simulates split, partial, and pending deliveries. Read item numbers as strings to keep leading zeros. The CSV timestamps are local Korean wall times. The generator never connects to PostgreSQL.

## Load and replay validated data

Run validation first. Configure a local PostgreSQL password file for `pipeline_user` on localhost and grant that role access to the `core` and `audit` schemas, including permission to create tables in `audit`. The loader connects to `purchase_pipeline`. Keep credentials outside the repository.

```bash
PYTHONPATH=src python -m purchase_pipeline.load data/processed/raw
PYTHONPATH=src python -m purchase_pipeline.load data/processed/raw
```

The default clean batch writes 4,423 rows on an empty database. Replaying it skips all 4,423. Each run uses PostgreSQL COPY into temporary tables, then merges in foreign-key order. A transaction-level advisory lock serializes loader runs. A failure rolls back all 11 merges and issue changes.

- Newer source timestamps update existing keys. Older rows and exact replays leave loaded_at unchanged.
- Equal timestamps with different source values produce VERSION_CONFLICT issues and preserve the stored row.
- Missing input keys do not delete existing records. Use separate databases to compare clean and faulty scenarios.
- `audit.load_issues` holds pending and quarantined rows from the latest successful run only. Positive record numbers identify source records. Negative numbers enumerate database version conflicts within each table, with both versions stored in the JSON payload.

For integration tests, use an empty development database with the core DDL installed. The connection uses libpq environment settings and must be able to assume the pipeline_user role. Tests roll back their writes and skip when customer data already exists.

```bash
RUN_DB_TESTS=1 PYTHONPATH=src python -m unittest discover -s tests -v
```

## Incremental loading and deletion review

Validate a complete export before every run. An initial full load records the maximum validated source timestamp per table in `audit.load_watermark`. Checkpoints and data commit together.

```bash
PYTHONPATH=src python -m purchase_pipeline.load data/processed/raw --incremental --lookback-hours 48
PYTHONPATH=src python -m purchase_pipeline.load data/processed/raw --check-deletions
```

- Incremental mode scans the validated CSV locally and sends rows at or after each watermark minus the lookback to PostgreSQL. Missing checkpoints or unresolved issues trigger a full scan and transfer for the affected scope. On a clean default replay, 4,366 rows were filtered before COPY and 57 were checked and skipped.
- The 48-hour window is configurable. Older late arrivals and corrections outside it require periodic full replays. Do not supply partial files to the validator or loader.
- Use `--check-deletions` only after confirming that all exports cover the same full scope. It runs a full merge, rejects snapshots with unresolved issues, and compares source keys with stored keys. Missing keys stay in `audit.deletion_candidates` until a later complete comparison resolves them. No business rows are removed or marked deleted automatically.
- Run the loader before installing or refreshing the reconciliation SQL so the audit tables exist.

```sql
SELECT * FROM audit.load_watermark ORDER BY source_table;
SELECT * FROM audit.deletion_candidates ORDER BY first_detected_at;
```

## Reconcile deliveries

After the first load, install the audit function and view as the project role.

```bash
psql -X -h localhost -U pipeline_user -d purchase_pipeline --single-transaction -v ON_ERROR_STOP=1 -f sql/reconcile.sql
```

```sql
SELECT status, count(*), sum(scm_qty), sum(erp_qty), sum(amount_delta)
FROM audit.reconcile_deliveries()
GROUP BY status;

SELECT * FROM audit.reconcile_deliveries() WHERE review_required;
SELECT * FROM audit.erp_progress_issues;
```

SCM deliveries link to orders through reservations. ERP deliveries link through progress records. Aggregating each stream before joining prevents multiplication of split deliveries. Deltas are SCM minus ERP. With the default clean data after the last source timestamp, 232 lines match and 80 have no linked deliveries.

The function accepts a timestamp cutoff and a grace interval. For example, use
`audit.reconcile_deliveries('2027-01-01 00:00:00+09', interval '0 hours')`
for a settled snapshot. The default 48-hour grace period is a project assumption. A discrepancy is PENDING until the latest observed change on that line ages past the grace period. After that, the function reports SCM_ONLY, ERP_ONLY, QUANTITY_MISMATCH or AMOUNT_MISMATCH. Both deltas remain visible when both differ. INVALID_PROGRESS flags a link quantity that differs from its ERP detail.

The cutoff filters current source versions and cannot reconstruct overwritten history. MATCH means aggregate agreement only. NO_DELIVERY means neither side has linked deliveries. Any unresolved load issue, deletion candidate, or missing or inconsistent ERP link flags the entire snapshot for review. Inspect the audit view and audit.load_issues before publishing results. The view shows current ERP links independently of the function cutoff.

## Publish the procurement mart

Install the mart after loading a clean snapshot and installing reconciliation. Run the refresh again after each successful load.

```bash
psql -X -h localhost -U pipeline_user -d purchase_pipeline -v ON_ERROR_STOP=1 --single-transaction -f sql/create_mart.sql -c 'SELECT mart.refresh()'
psql -X -h localhost -U pipeline_user -d purchase_pipeline -f sql/mart_reports.sql
```

The refresh shares the loader lock and rebuilds both facts in one transaction. Pending records, unresolved load errors, deletion candidates, unlinked deliveries or unequal totals block publication. A blocked refresh leaves the previous snapshot available.

| Object | Grain and purpose |
| --- | --- |
| mart.dim_customer | One observed customer name version per source key and start time (SCD Type 2) |
| mart.dim_item | Latest attributes per item (Type 1) |
| mart.dim_date | One calendar day across order, due and delivery dates |
| mart.fact_purchase | One ERP purchase order line, including stopped and unconfirmed lines |
| mart.fact_delivery | One ERP delivery line linked to its order line through progress |
| mart.order_fulfillment | One order line with cumulative delivery totals and first completion date |
| mart.monthly_procurement | Order month, supplier ID and historical name, confirmed and non-stopped lines only |

Customer names are observed at refresh time. A change starts a new version at the source modification timestamp. The first observed name covers earlier dates by assumption. Orders and deliveries use the version active at the end of their Korean business day. Changes between refreshes cannot be reconstructed from the latest source state.

### Default synthetic snapshot

The 264 eligible order lines total 558,992,644.36 in purchase value. The 584 ERP delivery lines total 332,032,868.98. Split shipments are aggregated before joining order amounts.

- **Quantity fulfillment** is 74,132 delivered units divided by 128,794 ordered units (57.56%). This assumes a common unit across synthetic items.
- **On-time completion** counts lines fully delivered by the due date. Overdue open lines count as failures. Open lines not yet due and rows without due dates are excluded. After all due dates, 60 of 264 lines qualify (22.73%).
- **Mean lead time** is 4.63 calendar days across 60 completed lines. Completion occurs when cumulative ERP deliveries first reach the ordered quantity.

The rollback-only mart tests seed a temporary fixture when the database is empty. Run them with `RUN_DB_TESTS=1 PYTHONPATH=src python -m unittest discover -s tests -p test_mart.py`.
