"""End-to-end run against the synthetic sample data.

    python -m scripts.run_local
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ingestion import landing, sources           # noqa: E402
from load.warehouse import SqliteWarehouse       # noqa: E402
from quality import checks                       # noqa: E402
from transform import build_staging              # noqa: E402
from transform.run_models import run_models      # noqa: E402

RUN_LOG_DDL = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id     TEXT PRIMARY KEY,
    run_day    TEXT NOT NULL,
    status     TEXT NOT NULL,
    inserted   INTEGER NOT NULL,
    skipped    INTEGER NOT NULL,
    checks     INTEGER NOT NULL,
    failed     INTEGER NOT NULL,
    finished_at TEXT NOT NULL
);
"""


def run(warehouse_path: Path | None = None, sample_dir: Path | None = None) -> dict:
    sample_dir = sample_dir or ROOT / "data" / "sample"
    warehouse_path = warehouse_path or ROOT / "build" / "warehouse.db"
    day = date.today().isoformat()

    wh = SqliteWarehouse(warehouse_path)
    conn = wh.conn
    conn.executescript(RUN_LOG_DDL)

    csv_records = sources.read_csv(sample_dir / "products_export.csv")
    jsonl_records = sources.read_jsonl(sample_dir / "price_feed.jsonl")

    ins_csv, skip_csv = landing.land(conn, csv_records, "storefront_csv", day)
    ins_jsonl, skip_jsonl = landing.land(conn, jsonl_records, "partner_feed", day)
    print(f"[1/4] land        csv={ins_csv} jsonl={ins_jsonl} duplicates_skipped={skip_csv + skip_jsonl}")

    stg_rows = build_staging.build(conn)
    print(f"[2/4] staging     {stg_rows} rows -> stg_products")

    models = run_models(conn)
    dim = wh.scalar("SELECT COUNT(*) FROM dim_product")
    fct = wh.scalar("SELECT COUNT(*) FROM fct_price_daily")
    print(f"[3/4] models      {', '.join(models)} dim_product={dim} fct_price_daily={fct}")

    results = checks.run_checks(conn, day)
    ok, failed = checks.gate(results)
    print(f"[4/4] quality     {len(results) - len(failed)}/{len(results)} checks passed")
    for item in failed:
        print(f"      FAILED {item.name}: {item.detail}")

    status = "ok" if ok else "blocked"
    run_id = "run-" + datetime.now().strftime("%Y%m%dT%H%M%S-%f")[:-3]
    conn.execute(
        "INSERT OR REPLACE INTO pipeline_runs VALUES (?,?,?,?,?,?,?,datetime('now'))",
        (run_id, day, status, ins_csv + ins_jsonl, skip_csv + skip_jsonl, len(results), len(failed)),
    )
    conn.commit()

    log_dir = ROOT / "runs"
    log_dir.mkdir(exist_ok=True)
    payload = {
        "run_id": run_id,
        "day": day,
        "status": status,
        "inserted": ins_csv + ins_jsonl,
        "skipped": skip_csv + skip_jsonl,
        "checks": [{"name": r.name, "passed": r.passed, "detail": r.detail} for r in results],
    }
    (log_dir / f"{run_id}.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    print(f"run {status}  warehouse={warehouse_path}  log=runs/{run_id}.json")
    wh.close()
    return payload


if __name__ == "__main__":
    result = run()
    sys.exit(0 if result["status"] == "ok" else 1)
