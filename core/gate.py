"""Gold-layer safety net.

SQLite DDL is not transactional, so "roll back on a failed check" cannot be a
plain `BEGIN ... ROLLBACK`. Instead the publish step keeps a copy of the current
gold tables, and restores them if the gate fails. Cheap for the table sizes this
pipeline targets, and it makes the promise in the README true:

    old gold stays readable because we snapshot, rebuild, and only then promote.
"""
from __future__ import annotations

import sqlite3

from .errors import GateBlocked

DEFAULT_GOLD_TABLES = ("dim_product", "fct_price_daily")


def _exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def snapshot(conn: sqlite3.Connection, tables: tuple[str, ...] = DEFAULT_GOLD_TABLES) -> list[str]:
    """Copy each gold table to `_backup_<name>`. Returns the tables copied."""
    copied = []
    for table in tables:
        if not _exists(conn, table):
            continue
        backup = f"_backup_{table}"
        conn.execute(f"DROP TABLE IF EXISTS {backup}")
        conn.execute(f"CREATE TABLE {backup} AS SELECT * FROM {table}")
        copied.append(table)
    conn.commit()
    return copied


def restore(conn: sqlite3.Connection, tables: tuple[str, ...] = DEFAULT_GOLD_TABLES) -> list[str]:
    """Swap the snapshots back in, replacing whatever the failed run wrote."""
    restored = []
    for table in tables:
        backup = f"_backup_{table}"
        if not _exists(conn, backup):
            continue
        conn.execute(f"DROP TABLE IF EXISTS {table}")
        conn.execute(f"ALTER TABLE {backup} RENAME TO {table}")
        restored.append(table)
    conn.commit()
    return restored


def drop_snapshots(conn: sqlite3.Connection, tables: tuple[str, ...] = DEFAULT_GOLD_TABLES) -> None:
    for table in tables:
        conn.execute(f"DROP TABLE IF EXISTS _backup_{table}")
    conn.commit()


def enforce(
    conn: sqlite3.Connection,
    passed: bool,
    failed_names: list[str],
    tables: tuple[str, ...] = DEFAULT_GOLD_TABLES,
) -> list[str]:
    """Promote or roll back. Raises `GateBlocked` after restoring on failure."""
    if passed:
        drop_snapshots(conn, tables)
        return []
    restored = restore(conn, tables)
    drop_snapshots(conn, tables)
    raise GateBlocked(failed_names, detail=f"restored: {', '.join(restored) or 'nothing'}")