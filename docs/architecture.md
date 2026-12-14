# Architecture and decision log

## Layers

| Layer | Table | Materialisation | Owner |
|---|---|---|---|
| Bronze | `raw_products` | append-only, PK `(ingest_date, source, natural_key)` | ingestion |
| Silver | `stg_products` | rebuilt each run, typed | transform |
| Gold | `dim_product`, `fct_price_daily` | rebuilt each run inside a transaction | transform |
| Control | `pipeline_runs`, `runs/*.json` | append-only | runner |

## Run sequence

1. `landing.land()` inserts with `INSERT OR IGNORE`; duplicates across a re-delivery
   are counted, not raised. Re-running the same day therefore changes nothing.
2. `build_staging.build()` drops and recreates silver from bronze.
3. `run_models()` executes `models/*.sql` in filename order (10_, 20_ ...). Add a
   model by dropping a numbered file in the folder; no code change needed.
4. `quality.run_checks()` runs six assertions. `gate()` returns failure if any fail.
5. On failure the gold tables are rolled back and the run is recorded as `blocked`;
   the previous published state survives.

## Why SQLite in the demo

Reviewers must be able to run this in one command. Everything warehouse-specific
is confined to `load/warehouse.py`, so the migration to Postgres or BigQuery is an
adapter swap, not a rewrite. Notes for each target are in that file.

## Scaling path

- 10⁶–10⁷ rows: current approach is fine; add indexes on `stg_products(sku, ingest_date)`.
- 10⁸+: move silver/gold into Spark or BigQuery, keep the same contract and checks.
- Incremental: add a `watermark` table and switch bronze to `MERGE` on natural key.
