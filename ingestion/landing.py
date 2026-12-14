"""Bronze layer: append-only raw landing, idempotent on (day, source, key)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

RAW_DDL = """
CREATE TABLE IF NOT EXISTS raw_products (
    ingest_date TEXT NOT NULL,
    source      TEXT NOT NULL,
    natural_key TEXT NOT NULL,
    payload     TEXT NOT NULL,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (ingest_date, source, natural_key)
);
"""

KEY_CANDIDATES = ("sku", "id", "product_id")


def ensure_raw(conn: sqlite3.Connection) -> None:
    conn.executescript(RAW_DDL)


def natural_key(record: dict, candidates: tuple[str, ...] = KEY_CANDIDATES) -> str | None:
    """First non-empty candidate column, normalised so re-deliveries collide."""
    for key in candidates:
        value = record.get(key)
        if value not in (None, ""):
            return str(value).strip().upper()
    return None


def land(
    conn: sqlite3.Connection,
    records: list[dict],
    source: str,
    ingest_date: str,
    key_columns: tuple[str, ...] = KEY_CANDIDATES,
) -> tuple[int, int]:
    """Return (inserted, skipped). Skipped = already present or no usable key."""
    ensure_raw(conn)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    inserted = skipped = 0
    for record in records:
        key = natural_key(record, key_columns)
        if key is None:
            skipped += 1
            continue
        cur = conn.execute(
            "INSERT OR IGNORE INTO raw_products "
            "(ingest_date, source, natural_key, payload, ingested_at) VALUES (?,?,?,?,?)",
            (ingest_date, source, key, json.dumps(record, ensure_ascii=False), now),
        )
        if cur.rowcount:
            inserted += 1
        else:
            skipped += 1
    conn.commit()
    return inserted, skipped