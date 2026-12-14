"""Run ledger: one row per run in `pipeline_runs`, one JSON file per run in `runs/`.

The table is what a scheduler or a dashboard queries; the files are what a
human reads when a run failed at 03:00. Both are written from the same object,
so they cannot disagree.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

LEDGER_DDL = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id      TEXT PRIMARY KEY,
    run_day     TEXT NOT NULL,
    status      TEXT NOT NULL,
    inserted    INTEGER NOT NULL,
    skipped     INTEGER NOT NULL,
    checks      INTEGER NOT NULL,
    failed      INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    finished_at TEXT NOT NULL
);
"""


@dataclass
class CheckRecord:
    name: str
    passed: bool
    detail: str


@dataclass
class RunRecord:
    run_id: str
    run_day: str
    status: str
    inserted: int = 0
    skipped: int = 0
    checks: list[CheckRecord] = field(default_factory=list)
    duration_ms: int = 0
    sources: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    finished_at: str = ""

    @property
    def failed(self) -> list[CheckRecord]:
        return [c for c in self.checks if not c.passed]

    def as_dict(self) -> dict:
        payload = asdict(self)
        payload["failed"] = len(self.failed)
        return payload


def new_run_id(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return "run-" + now.strftime("%Y%m%dT%H%M%S-%f")[:-3]


def ensure_ledger(conn) -> None:
    """Create the table, and add columns that older databases are missing."""
    conn.executescript(LEDGER_DDL)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(pipeline_runs)")}
    if "duration_ms" not in columns:
        conn.execute("ALTER TABLE pipeline_runs ADD COLUMN duration_ms INTEGER NOT NULL DEFAULT 0")
    conn.commit()


def write_record(conn, record: RunRecord, log_dir: Path) -> Path:
    """Persist to both the table and the JSON file, return the file path."""
    ensure_ledger(conn)
    finished = record.finished_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record.finished_at = finished
    record.run_day = record.run_day or date.today().isoformat()

    conn.execute(
        "INSERT OR REPLACE INTO pipeline_runs "
        "(run_id, run_day, status, inserted, skipped, checks, failed, duration_ms, finished_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (
            record.run_id,
            record.run_day,
            record.status,
            record.inserted,
            record.skipped,
            len(record.checks),
            len(record.failed),
            record.duration_ms,
            finished,
        ),
    )
    conn.commit()

    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{record.run_id}.json"
    path.write_text(json.dumps(record.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def recent_runs(conn, limit: int = 10) -> list[dict]:
    ensure_ledger(conn)
    rows = conn.execute(
        "SELECT run_id, run_day, status, inserted, skipped, checks, failed, duration_ms "
        "FROM pipeline_runs ORDER BY finished_at DESC LIMIT ?",
        (limit,),
    ).fetchall()
    keys = ("run_id", "run_day", "status", "inserted", "skipped", "checks", "failed", "duration_ms")
    return [dict(zip(keys, row)) for row in rows]