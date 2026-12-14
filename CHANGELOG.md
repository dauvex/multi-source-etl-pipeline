# Changelog

## 0.2.0 - 2026-12-14

Config-driven runs, a real snapshot gate, and a wider test suite.

- **Config.** `config/pipeline.json` now drives sources, warehouse path and every
  threshold. `core/config.py` loads it over built-in defaults and rejects unknown
  keys, so a typo fails loudly instead of being ignored.
- **Gate.** `core/gate.py` snapshots the gold tables before the rebuild and
  restores them when a check fails. SQLite DDL is not transactional, so the
  previous "the old layer stays intact" claim is now enforced rather than implied.
- **Checks.** Four new rules: `stg.price_below_max`, `stg.currency_allowed`,
  `stg.name_coverage` and `fct.volume_drift` (tonight's row count against the
  median of the previous week). Ten checks total.
- **Sources.** Gzipped CSV/JSONL, a JSON array or `{"items": [...]}`, BOM
  stripping, a lenient JSONL reader that reports bad lines instead of raising,
  and HTTP retry on 429/5xx.
- **Run ledger.** `core/runlog.py` writes `pipeline_runs` and `runs/<run_id>.json`
  from one object, including duration and per-source counts. Existing databases
  get the new column through an `ALTER TABLE`.
- **Reporting.** `quality/report.py` renders checks as Markdown or CSV;
  `python -m scripts.report` summarises recent runs.
- **Backfill.** `python -m scripts.backfill --start ... --end ...` loops the
  pipeline over a date range, one ledger row per day.
- **Tests.** 44 tests across config, sources, checks and gate, up from 3.
- **CI.** GitHub Actions runs byte-compile, tests and a sample run on Python
  3.10, 3.11 and 3.12.

## 0.1.0 - 2026-12-13

First public cut: CSV + JSONL landing, staging, star schema, six quality checks,
publish gate, Airflow DAG, SQLite warehouse with Postgres and BigQuery sketches.