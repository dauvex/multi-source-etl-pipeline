"""Print the last few runs as Markdown.

    python -m scripts.report --limit 5
    python -m scripts.report --limit 5 --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import load_settings      # noqa: E402
from core.runlog import recent_runs       # noqa: E402
from load.warehouse import SqliteWarehouse  # noqa: E402


def build_report(limit: int = 5) -> str:
    settings = load_settings()
    if not settings.warehouse.exists():
        return f"No warehouse at {settings.warehouse}. Run `python -m scripts.run_local` first."
    wh = SqliteWarehouse(settings.warehouse)
    rows = recent_runs(wh.conn, limit)
    wh.close()
    if not rows:
        return "No runs recorded yet."

    lines = ["| Run | Day | Status | Inserted | Failed checks | Duration |", "|---|---|---|---|---|---|"]
    for row in rows:
        lines.append(
            f"| `{row['run_id']}` | {row['run_day']} | {row['status']} | "
            f"{row['inserted']} | {row['failed']}/{row['checks']} | {row['duration_ms']} ms |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Summarise recent pipeline runs.")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true", help="emit raw rows instead of Markdown")
    args = parser.parse_args(argv)

    if args.json:
        settings = load_settings()
        wh = SqliteWarehouse(settings.warehouse)
        rows = recent_runs(wh.conn, args.limit)
        wh.close()
        print(json.dumps(rows, indent=2))
        return 0

    print(build_report(args.limit))
    return 0


if __name__ == "__main__":
    sys.exit(main())