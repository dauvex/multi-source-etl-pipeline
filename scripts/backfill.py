"""Backfill a date range.

    python -m scripts.backfill --start 2026-12-01 --end 2026-12-07

Each day is a separate run, so the ledger keeps one row per day and a failure on
one date does not stop the rest unless `--stop-on-error` is passed. Useful when a
partner feed has been landing for a week but nobody scheduled the pipeline yet.
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.run_local import run   # noqa: E402


def daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current.isoformat()
        current += timedelta(days=1)


def parse_day(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from exc


def backfill(
    start: date,
    end: date,
    warehouse_path: Path | None = None,
    sample_dir: Path | None = None,
    stop_on_error: bool = False,
) -> list[dict]:
    if end < start:
        raise ValueError("end must not be before start")
    results = []
    for day in daterange(start, end):
        outcome = run(warehouse_path=warehouse_path, sample_dir=sample_dir, day=day)
        results.append(outcome)
        print(f"{day}  status={outcome['status']}  inserted={outcome['inserted']}")
        if outcome["status"] != "ok" and stop_on_error:
            print(f"stopping after {day}")
            break
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Backfill the pipeline over a date range.")
    parser.add_argument("--start", type=parse_day, required=True)
    parser.add_argument("--end", type=parse_day, required=True)
    parser.add_argument("--warehouse", type=Path, default=None)
    parser.add_argument("--sample-dir", type=Path, default=None)
    parser.add_argument("--stop-on-error", action="store_true")
    args = parser.parse_args(argv)

    results = backfill(
        args.start,
        args.end,
        warehouse_path=args.warehouse,
        sample_dir=args.sample_dir,
        stop_on_error=args.stop_on_error,
    )
    blocked = [r for r in results if r["status"] != "ok"]
    print(f"{len(results) - len(blocked)}/{len(results)} days published")
    return 0 if not blocked else 1


if __name__ == "__main__":
    sys.exit(main())