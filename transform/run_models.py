"""Tiny model runner: executes transform/models/*.sql in filename order."""
from __future__ import annotations

import sqlite3
from pathlib import Path

MODELS_DIR = Path(__file__).resolve().parent / "models"


def run_models(conn: sqlite3.Connection, models_dir: Path | None = None) -> list[str]:
    executed = []
    for sql_file in sorted((models_dir or MODELS_DIR).glob("*.sql")):
        conn.executescript(sql_file.read_text(encoding="utf-8"))
        executed.append(sql_file.name)
    conn.commit()
    return executed
