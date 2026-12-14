# Multi-source ETL pipeline — CSV + JSONL → warehouse, with a quality gate

**Problem.** A product team keeps its catalogue in three places: a nightly CSV export
from the storefront, a JSONL price feed from a partner, and a hand-maintained
spreadsheet. Every dashboard is rebuilt by hand, and two people routinely quote
different prices for the same SKU.

**What this repo does.** Lands both extracts into a raw layer, models them into a
small star schema, runs ten data-quality checks, and **refuses to publish** the
gold layer when a check fails. Runs on SQLite by default, so `git clone` →
`python -m scripts.run_local` works with no services to install. The loader has
adapters for Postgres and BigQuery (see `load/warehouse.py` and `docs/architecture.md`).

## Architecture

![Raw landing, staging, dimensional models, quality gate, publish or rollback](assets/architecture.svg)

```
 CSV export ─┐
             ├─► land (raw_products) ─► build staging ─► SQL models ─► quality gate ─► publish
 JSONL feed ─┘        idempotent            typed           dim/fct      6 checks        fct_price_daily
                         │                                                                  │
                         └──────────────── run log (pipeline_runs, runs/*.json) ◄───────────┘
```

Layers follow bronze / silver / gold. Raw is append-only and keyed by
`(ingest_date, source, natural_key)` so re-running the same day is a no-op.
Gold is dropped and rebuilt inside a transaction; if any check fails the
transaction is rolled back and the previous gold layer stays intact.

## Stack

- Python 3.10+ — reference run uses **stdlib only** (`csv`, `json`, `sqlite3`, `unittest`)
- SQL models for dimensional modelling (star schema: `dim_product`, `fct_price_daily`)
- Airflow DAG included as `dags/etl_daily.py` (import-guarded, not required to run the demo)
- Optional: `psycopg[binary]` for Postgres, `google-cloud-bigquery` for BigQuery

## Quickstart

```bash
python -m scripts.run_local          # build/warehouse.db from data/sample
python -m unittest discover -s tests -v   # 44 tests
```

Expected output:

```
[1/4] land        storefront_csv=6 partner_feed=4 duplicates_skipped=0
[2/4] staging     10 rows -> stg_products
[3/4] models      10_dim_product.sql, 20_fct_price_daily.sql dim_product=7 fct_price_daily=7
[4/4] quality     10/10 checks passed
run ok  warehouse=build/warehouse.db  log=runs/run-20261214T135925-200.json
```

Every run is written twice: a row in `pipeline_runs` for a scheduler to query,
and `runs/<run_id>.json` for the person reading it at 03:00. Two more entry
points use the same code path:

```bash
python -m scripts.backfill --start 2026-12-01 --end 2026-12-07   # one run per day
python -m scripts.report --limit 5                              # Markdown table of recent runs
```

Thresholds, source list and the warehouse path live in `config/pipeline.json`.
A missing key falls back to the default in `core/config.py`, an unknown key is
an error.

## Layout

| Path | Purpose |
|---|---|
| `config/pipeline.json` | sources, warehouse path, every threshold |
| `core/config.py` | settings loader, defaults, validation |
| `core/gate.py` | gold-table snapshot, restore-on-failure, `GateBlocked` |
| `core/runlog.py` | `pipeline_runs` table plus `runs/*.json`, one object behind both |
| `core/logging_utils.py` | one-line JSON logging, no formatter dependency |
| `ingestion/sources.py` | CSV / JSONL / JSON / gzip / HTTP readers with retry |
| `ingestion/detect.py` | format detection and `SourceSpec` to records |
| `ingestion/landing.py` | idempotent load into `raw_products` |
| `transform/build_staging.py` | typed staging table, one row per (sku, source, day) |
| `transform/models/*.sql` | dimensional models, executed in filename order |
| `quality/checks.py` | ten checks: keys, duplicates, price, currency, names, orphans, freshness, volume drift |
| `quality/report.py` | checks as Markdown or CSV |
| `load/warehouse.py` | `SqliteWarehouse` plus documented Postgres/BigQuery adapters |
| `scripts/run_local.py` | the whole pipeline in one command |
| `scripts/backfill.py` | the same pipeline over a date range |
| `scripts/report.py` | recent runs as a table |
| `tests/` | 44 tests: config, sources, checks, gate, end-to-end |

## Design decisions

1. **Publish gate, not a warning.** A failed check rolls back gold. Silent bad data
   is the expensive failure mode in reporting pipelines, so the pipeline stops.
   SQLite DDL is not transactional, so the rollback is a snapshot: copy the gold
   tables to `_backup_*`, rebuild, and restore them if any check fails. The gate
   raises `GateBlocked` with the names of the checks that failed.
2. **Idempotent by natural key.** `ingest_date + source + natural_key` means a
   re-delivered file cannot double-count, and a backfill is just a date loop.
3. **Stdlib first.** The demo has to run on a reviewer's laptop in one command.
   Warehouse-specific code sits behind one small adapter interface.
4. **Checks live next to models.** Quality rules are versioned with the SQL they
   guard, so a schema change and its assertion ship in the same commit.

## Limitations

- Single node, no distributed execution; fine to ~10⁷ rows, then move to Spark.
- Batch only — no CDC, no streaming.
- The BigQuery adapter is documented and interface-compatible but is not executed
  in tests (no credentials in CI). SQLite is the tested path.
- Sample data is synthetic; column names resemble a storefront catalogue, values are fake.

## License

Source-available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md).
You may read, run, study and modify this code for any noncommercial purpose.

**Commercial use** — deploying it inside a company's production system, shipping it
as part of paid delivery, or reselling it — requires a separate written license.
To discuss commercial licensing, open an issue here or reach the maintainer through
https://github.com/dauvex.

Required Notice: Copyright (c) 2026 Dauvex. All rights not expressly granted are reserved.
