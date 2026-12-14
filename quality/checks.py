"""Data-quality gate.

Each check answers one question about the data that is about to be published,
and reports a short human-readable detail either way. Thresholds come from
`config/pipeline.json` so a reviewer can tighten a rule without touching code.

Ordering matters for the reader, not for correctness: structural checks first
(keys, types), then business rules (price, currency), then the time-series check
that compares tonight's volume to the last week.
"""
from __future__ import annotations

import sqlite3
import statistics
from dataclasses import dataclass
from typing import Callable

from core.config import Thresholds


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str


@dataclass
class CheckContext:
    conn: sqlite3.Connection
    expected_day: str
    thresholds: Thresholds


def _scalar(conn: sqlite3.Connection, sql: str, params: tuple = ()):
    return conn.execute(sql, params).fetchone()[0]


def _null_ratio(conn: sqlite3.Connection, column: str) -> float:
    total = _scalar(conn, "SELECT COUNT(*) FROM stg_products")
    if not total:
        return 0.0
    nulls = _scalar(conn, f"SELECT COUNT(*) FROM stg_products WHERE {column} IS NULL")
    return nulls / total


def check_sku_not_null(ctx: CheckContext) -> tuple[bool, str]:
    nulls = _scalar(ctx.conn, "SELECT COUNT(*) FROM stg_products WHERE sku IS NULL")
    return nulls == 0, f"null skus={nulls}"


def check_unique_per_source(ctx: CheckContext) -> tuple[bool, str]:
    groups = _scalar(
        ctx.conn,
        "SELECT COUNT(*) FROM (SELECT sku, source, ingest_date, COUNT(*) c "
        "FROM stg_products GROUP BY 1,2,3 HAVING c > 1)",
    )
    return groups == 0, f"duplicate groups={groups}"


def check_price_positive(ctx: CheckContext) -> tuple[bool, str]:
    bad = _scalar(
        ctx.conn,
        "SELECT COUNT(*) FROM stg_products WHERE price IS NOT NULL AND price <= ?",
        (ctx.thresholds.price_min,),
    )
    return bad == 0, f"prices <= {ctx.thresholds.price_min:g}={bad}"


def check_price_below_max(ctx: CheckContext) -> tuple[bool, str]:
    high = _scalar(
        ctx.conn,
        "SELECT COUNT(*) FROM stg_products WHERE price IS NOT NULL AND price > ?",
        (ctx.thresholds.price_max,),
    )
    return high == 0, f"prices above {ctx.thresholds.price_max:g}={high}"


def check_currency_allowed(ctx: CheckContext) -> tuple[bool, str]:
    allowed = ctx.thresholds.allowed_currencies
    placeholders = ",".join("?" for _ in allowed)
    stray = _scalar(
        ctx.conn,
        f"SELECT COUNT(*) FROM stg_products WHERE currency IS NOT NULL AND currency NOT IN ({placeholders})",
        allowed,
    )
    return stray == 0, f"unexpected currencies={stray}"


def check_name_coverage(ctx: CheckContext) -> tuple[bool, str]:
    ratio = _null_ratio(ctx.conn, "name_norm")
    limit = ctx.thresholds.max_null_ratio
    return ratio <= limit, f"blank names={ratio:.0%} (limit {limit:.0%})"


def check_fct_price_range(ctx: CheckContext) -> tuple[bool, str]:
    wild = _scalar(
        ctx.conn,
        "SELECT COUNT(*) FROM fct_price_daily WHERE avg_price > ?",
        (ctx.thresholds.price_max,),
    )
    return wild == 0, f"implausible prices={wild}"


def check_referential_dim(ctx: CheckContext) -> tuple[bool, str]:
    orphans = _scalar(
        ctx.conn,
        "SELECT COUNT(*) FROM fct_price_daily f "
        "LEFT JOIN dim_product d USING (sku) WHERE d.sku IS NULL",
    )
    return orphans == 0, f"orphan fact rows={orphans}"


def check_freshness_volume(ctx: CheckContext) -> tuple[bool, str]:
    rows = _scalar(
        ctx.conn, "SELECT COUNT(*) FROM fct_price_daily WHERE ingest_date = ?", (ctx.expected_day,)
    )
    return rows >= ctx.thresholds.min_rows, f"rows for {ctx.expected_day}={rows}"


def check_volume_drift(ctx: CheckContext) -> tuple[bool, str]:
    """Compare tonight's row count with the median of the previous week.

    A pipeline that silently produces half its usual rows is the failure this
    catches. Companies < 3 days of history are skipped rather than guessed at.
    """
    rows = ctx.conn.execute(
        "SELECT ingest_date, COUNT(*) FROM fct_price_daily "
        "WHERE ingest_date < ? GROUP BY ingest_date ORDER BY ingest_date DESC LIMIT 7",
        (ctx.expected_day,),
    ).fetchall()
    today = _scalar(
        ctx.conn, "SELECT COUNT(*) FROM fct_price_daily WHERE ingest_date = ?", (ctx.expected_day,)
    )
    if len(rows) < 3:
        return True, f"skipped, history={len(rows)} days"
    median = statistics.median(count for _, count in rows)
    if median == 0:
        return True, "skipped, median=0"
    drift = abs(today - median) / median
    limit = ctx.thresholds.volume_drift_ratio
    return drift <= limit, f"today={today} median={median:g} drift={drift:.0%} (limit {limit:.0%})"


CHECKS: tuple[tuple[str, Callable[[CheckContext], tuple[bool, str]]], ...] = (
    ("stg.sku_not_null", check_sku_not_null),
    ("stg.unique_per_source", check_unique_per_source),
    ("stg.price_positive", check_price_positive),
    ("stg.price_below_max", check_price_below_max),
    ("stg.currency_allowed", check_currency_allowed),
    ("stg.name_coverage", check_name_coverage),
    ("fct.price_in_range", check_fct_price_range),
    ("fct.referential_dim", check_referential_dim),
    ("fct.freshness_volume", check_freshness_volume),
    ("fct.volume_drift", check_volume_drift),
)


def run_checks(
    conn: sqlite3.Connection,
    expected_day: str,
    thresholds: Thresholds | None = None,
) -> list[CheckResult]:
    """Run every check. A check that cannot run counts as a failure, loudly."""
    ctx = CheckContext(conn=conn, expected_day=expected_day, thresholds=thresholds or Thresholds())
    results: list[CheckResult] = []
    for name, fn in CHECKS:
        try:
            passed, detail = fn(ctx)
        except sqlite3.Error as exc:
            passed, detail = False, f"check could not run: {exc}"
        results.append(CheckResult(name, passed, detail))
    return results


def gate(results: list[CheckResult]) -> tuple[bool, list[CheckResult]]:
    failed = [r for r in results if not r.passed]
    return (not failed), failed


def summarise(results: list[CheckResult]) -> str:
    passed = sum(1 for r in results if r.passed)
    return f"{passed}/{len(results)} checks passed"