"""Data-quality gate. Each check returns (name, passed, detail)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


def _scalar(conn: sqlite3.Connection, sql: str, params: tuple = ()):
    return conn.execute(sql, params).fetchone()[0]


def run_checks(conn: sqlite3.Connection, expected_day: str) -> list[CheckResult]:
    results: list[CheckResult] = []

    nulls = _scalar(conn, "SELECT COUNT(*) FROM stg_products WHERE sku IS NULL")
    results.append(CheckResult("stg.sku_not_null", nulls == 0, f"null skus={nulls}"))

    dupes = _scalar(
        conn,
        "SELECT COUNT(*) FROM (SELECT sku, source, ingest_date, COUNT(*) c "
        "FROM stg_products GROUP BY 1,2,3 HAVING c > 1)",
    )
    results.append(CheckResult("stg.unique_per_source", dupes == 0, f"duplicate groups={dupes}"))

    bad_price = _scalar(conn, "SELECT COUNT(*) FROM stg_products WHERE price IS NOT NULL AND price <= 0")
    results.append(CheckResult("stg.price_positive", bad_price == 0, f"non-positive prices={bad_price}"))

    wild = _scalar(conn, "SELECT COUNT(*) FROM fct_price_daily WHERE avg_price > 100000")
    results.append(CheckResult("fct.price_in_range", wild == 0, f"implausible prices={wild}"))

    orphans = _scalar(
        conn,
        "SELECT COUNT(*) FROM fct_price_daily f LEFT JOIN dim_product d USING (sku) WHERE d.sku IS NULL",
    )
    results.append(CheckResult("fct.referential_dim", orphans == 0, f"orphan fact rows={orphans}"))

    volume = _scalar(conn, "SELECT COUNT(*) FROM fct_price_daily WHERE ingest_date = ?", (expected_day,))
    results.append(CheckResult("fct.freshness_volume", volume > 0, f"rows for {expected_day}={volume}"))

    return results


def gate(results: list[CheckResult]) -> tuple[bool, list[CheckResult]]:
    failed = [r for r in results if not r.passed]
    return (not failed), failed
