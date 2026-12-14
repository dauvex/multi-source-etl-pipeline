"""End-to-end run against the synthetic sample data.

    python -m scripts.run_local
    python -m scripts.run_local --day 2026-12-01 --config config/pipeline.json

The function returns the same payload that is written to `runs/<run_id>.json`,
so tests can assert on it without reading files.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import gate, runlog                              # noqa: E402
from core.config import Settings, load_settings            # noqa: E402
from core.errors import GateBlocked, SourceError           # noqa: E402
from ingestion import detect, landing                      # noqa: E402
from load.warehouse import SqliteWarehouse                 # noqa: E402
from quality import checks                                 # noqa: E402
from transform import build_staging                        # noqa: E402
from transform.run_models import run_models                # noqa: E402


def _settings(
    warehouse_path: Path | None,
    sample_dir: Path | None,
    config_path: Path | None,
    thresholds,
) -> Settings:
    settings = load_settings(config_path)
    overrides = {}
    if warehouse_path is not None:
        overrides["warehouse"] = Path(warehouse_path)
    if sample_dir is not None:
        overrides["sample_dir"] = Path(sample_dir)
    if thresholds is not None:
        overrides["thresholds"] = thresholds
    return settings.with_overrides(**overrides) if overrides else settings


def run(
    warehouse_path: Path | None = None,
    sample_dir: Path | None = None,
    config_path: Path | None = None,
    day: str | None = None,
    thresholds=None,
    quiet: bool = False,
) -> dict:
    settings = _settings(warehouse_path, sample_dir, config_path, thresholds)
    run_day = day or date.today().isoformat()
    started = time.perf_counter()
    say = (lambda *a: None) if quiet else print

    wh = SqliteWarehouse(settings.warehouse)
    conn = wh.conn
    runlog.ensure_ledger(conn)
    record = runlog.RunRecord(run_id=runlog.new_run_id(), run_day=run_day, status="running")

    kept = gate.snapshot(conn)
    if kept:
        say(f"[0/4] snapshot    kept={','.join(kept)}")

    inserted = skipped = 0
    try:
        for spec in settings.sources:
            records = detect.load_records(spec, settings.sample_dir)
            ins, skip = landing.land(conn, records, spec.name, run_day, spec.key_columns)
            record.sources[spec.name] = ins
            inserted += ins
            skipped += skip
            if not records and spec.required:
                record.notes.append(f"source {spec.name} returned no rows")
    except SourceError as exc:
        record.status = "source_error"
        record.notes.append(str(exc))
        record.inserted, record.skipped = inserted, skipped
        record.duration_ms = int((time.perf_counter() - started) * 1000)
        runlog.write_record(conn, record, settings.run_log_dir)
        wh.close()
        raise

    detail = " ".join(f"{name}={count}" for name, count in record.sources.items())
    say(f"[1/4] land        {detail} duplicates_skipped={skipped}")

    stg_rows = build_staging.build(conn)
    say(f"[2/4] staging     {stg_rows} rows -> stg_products")

    models = run_models(conn)
    dim = wh.scalar("SELECT COUNT(*) FROM dim_product")
    fct = wh.scalar("SELECT COUNT(*) FROM fct_price_daily")
    say(f"[3/4] models      {', '.join(models)} dim_product={dim} fct_price_daily={fct}")

    results = checks.run_checks(conn, run_day, settings.thresholds)
    record.checks = [runlog.CheckRecord(r.name, r.passed, r.detail) for r in results]
    ok, failed = checks.gate(results)
    say(f"[4/4] quality     {checks.summarise(results)}")
    for item in failed:
        say(f"      FAILED {item.name}: {item.detail}")

    record.inserted, record.skipped = inserted, skipped
    try:
        gate.enforce(conn, ok, [f.name for f in failed])
    except GateBlocked as exc:
        record.status = "blocked"
        record.notes.append(exc.detail)
        say(f"publish blocked, {exc.detail}")
    else:
        record.status = "ok"

    record.duration_ms = int((time.perf_counter() - started) * 1000)
    log_path = runlog.write_record(conn, record, settings.run_log_dir)
    say(f"run {record.status}  warehouse={settings.warehouse}  log={log_path.relative_to(ROOT)}")

    payload = record.as_dict()
    wh.close()
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the ETL pipeline end to end.")
    parser.add_argument("--config", type=Path, default=None, help="path to pipeline.json")
    parser.add_argument("--warehouse", type=Path, default=None, help="sqlite file to build")
    parser.add_argument("--sample-dir", type=Path, default=None, help="directory holding the feeds")
    parser.add_argument("--day", default=None, help="ingest date, defaults to today")
    args = parser.parse_args(argv)

    result = run(
        warehouse_path=args.warehouse,
        sample_dir=args.sample_dir,
        config_path=args.config,
        day=args.day,
    )
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())