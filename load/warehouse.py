"""Warehouse adapters. SQLite is the tested implementation; the other two are
interface-compatible sketches you would finish on a real project."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class SqliteWarehouse:
    dialect = "sqlite"

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row

    def execute(self, sql: str, params: tuple = ()):
        return self.conn.execute(sql, params)

    def script(self, sql: str) -> None:
        self.conn.executescript(sql)

    def scalar(self, sql: str, params: tuple = ()):
        return self.conn.execute(sql, params).fetchone()[0]

    def commit(self) -> None:
        self.conn.commit()

    def rollback(self) -> None:
        self.conn.rollback()

    def close(self) -> None:
        self.conn.close()


class PostgresWarehouse:
    """Same surface as SqliteWarehouse, backed by psycopg 3.

    Mapping notes: JSON columns become jsonb, `DROP TABLE IF EXISTS ... CREATE
    TABLE AS` still works, and `?` placeholders must be rewritten to `%s`.
    """
    dialect = "postgres"

    def __init__(self, dsn: str):  # pragma: no cover - requires a live database
        import psycopg

        self.conn = psycopg.connect(dsn)

    def execute(self, sql: str, params: tuple = ()):  # pragma: no cover
        return self.conn.execute(sql.replace("?", "%s"), params)


class BigQueryWarehouse:
    """Sketch: BigQuery has no transactional DDL, so the publish gate becomes
    write-to-temp-table → checks → `CREATE OR REPLACE TABLE ... AS SELECT * FROM temp`."""
    dialect = "bigquery"

    def __init__(self, project: str, dataset: str):  # pragma: no cover
        from google.cloud import bigquery

        self.client = bigquery.Client(project=project)
        self.dataset = dataset
