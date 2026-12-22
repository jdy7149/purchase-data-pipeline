# Purchase Data Pipeline

This project explores how to turn purchase records from an ERP system into reliable procurement reports. It uses synthetic CSV data to model a common reporting problem. If a purchase file contains invalid rows or arrives twice, how can we keep valid purchases without counting them twice?

**Status** — The Python development environment and package structure are ready. The pipeline is still in development.

## Planned workflow

1. Generate synthetic purchase records and read the CSV files with pandas.
2. Validate each row and isolate rejected records for review.
3. Load valid purchases into PostgreSQL using psycopg. Reprocessing the same file should leave purchase totals unchanged.
4. Aggregate purchases with SQL to build a reporting data mart.

The project will use pytest for automated tests, Docker Compose for local services, and GitHub Actions for continuous integration.

## Local setup

The development environment uses Ubuntu 22.04, Python 3.10.12, and pandas 2.3.3. Start with Python 3.10 and its `venv` module installed. Run these commands in Bash from the repository root.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Verify the environment.

```bash
python -m pip check
python -c "import sys, pandas; print(sys.executable, pandas.__version__)"
```

The interpreter path should end in `.venv/bin/python`, and pandas should report `2.3.3`. In a new terminal, run `source .venv/bin/activate` again from the repository root.

## Project layout

| Path | Purpose |
| --- | --- |
| `src/purchase_pipeline/` | Python package for pipeline code |
| `data/raw/` | Original CSV inputs |
| `data/processed/` | Outputs derived from the original files |
| `sql/` | Database schema and reporting queries |
| `tests/` | Automated tests |
| `requirements.txt` | Pinned Python dependencies |
