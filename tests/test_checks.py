"""Quality checks against hand-built tables, one failure at a time."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import Thresholds          # noqa: E402
from quality import checks                  # noqa: E402

DAY = "2026-12-10"

STG_DDL = (
    "CREATE TABLE stg_products (ingest_date TEXT, source TEXT, sku TEXT,"
    " name_norm TEXT, price REAL, currency TEXT, payload TEXT)"
)
DIM_DDL = "CREATE TABLE dim_product (sku TEXT, name_norm TEXT, currency TEXT)"
FCT_DDL = (
    "CREATE TABLE fct_price_daily (ingest_date TEXT, sku TEXT, avg_price REAL, observations INT)"
)


_OPEN = []


def build(stg_rows, fct_rows=(), dim_rows=()):
    conn = sqlite3.connect(":memory:")
    conn.executescript(f"{STG_DDL};{DIM_DDL};{FCT_DDL};")
    conn.executemany("INSERT INTO stg_products VALUES (?,?,?,?,?,?,?)", stg_rows)
    conn.executemany("INSERT INTO fct_price_daily VALUES (?,?,?,?)", fct_rows)
    conn.executemany("INSERT INTO dim_product VALUES (?,?,?)", dim_rows)
    _OPEN.append(conn)
    return conn


def good_rows(day=DAY, price=10.0, currency="USD"):
    return [
        (day, "csv", "S1", "steel bottle", price, currency, "{}"),
        (day, "feed", "S1", "steel bottle", price + 1, currency, "{}"),
        (day, "csv", "S2", "ceramic mug", price * 2, currency, "{}"),
    ]


def good_facts(day=DAY, count=3, price=10.0):
    return [(day, f"S{i}", price, 1) for i in range(count)]


def by_name(results):
    return {r.name: r for r in results}


class ChecksTest(unittest.TestCase):
    def tearDown(self):
        while _OPEN:
            _OPEN.pop().close()

    def test_all_pass_on_clean_data(self):
        conn = build(good_rows(), good_facts(), [("S0", "a", "USD"), ("S1", "a", "USD"), ("S2", "b", "USD")])
        results = checks.run_checks(conn, DAY)
        failed = [r for r in results if not r.passed]
        self.assertEqual(failed, [], msg=[r.detail for r in failed])
        self.assertEqual(len(results), len(checks.CHECKS))
        self.assertEqual(checks.summarise(results), f"{len(results)}/{len(results)} checks passed")

    def test_blank_name_fails_coverage(self):
        rows = good_rows()
        rows[0] = (DAY, "csv", "S1", None, 10.0, "USD", "{}")
        conn = build(rows, good_facts())
        self.assertFalse(by_name(checks.run_checks(conn, DAY))["stg.name_coverage"].passed)

    def test_unexpected_currency_fails(self):
        conn = build(good_rows(currency="XYZ"), good_facts())
        result = by_name(checks.run_checks(conn, DAY))["stg.currency_allowed"]
        self.assertFalse(result.passed)
        self.assertIn("unexpected currencies=3", result.detail)

    def test_price_above_max_fails(self):
        conn = build(good_rows(price=200_000.0), good_facts())
        self.assertFalse(by_name(checks.run_checks(conn, DAY))["stg.price_below_max"].passed)

    def test_threshold_changes_are_respected(self):
        conn = build(good_rows(price=50.0), good_facts())
        strict = checks.run_checks(conn, DAY, Thresholds(price_max=20.0))
        loose = checks.run_checks(conn, DAY, Thresholds(price_max=100.0))
        self.assertFalse(by_name(strict)["stg.price_below_max"].passed)
        self.assertTrue(by_name(loose)["stg.price_below_max"].passed)

    def test_orphan_fact_fails_referential(self):
        conn = build(good_rows(), good_facts(), [("S1", "a", "USD")])
        self.assertFalse(by_name(checks.run_checks(conn, DAY))["fct.referential_dim"].passed)

    def test_volume_drift_skips_without_history(self):
        conn = build(good_rows(), good_facts())
        result = by_name(checks.run_checks(conn, DAY))["fct.volume_drift"]
        self.assertTrue(result.passed)
        self.assertIn("skipped", result.detail)

    def test_volume_drift_catches_a_drop(self):
        facts = []
        for day in ("2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07"):
            facts.extend([(day, f"S{i}", 10.0, 1) for i in range(20)])
        facts.extend(good_facts(count=2))
        conn = build(good_rows(), facts)
        result = by_name(checks.run_checks(conn, DAY))["fct.volume_drift"]
        self.assertFalse(result.passed)
        self.assertIn("median=20", result.detail)

    def test_volume_drift_tolerates_small_noise(self):
        facts = []
        for day in ("2026-12-05", "2026-12-06", "2026-12-07"):
            facts.extend([(day, f"S{i}", 10.0, 1) for i in range(20)])
        facts.extend(good_facts(count=18))
        conn = build(good_rows(), facts)
        self.assertTrue(by_name(checks.run_checks(conn, DAY))["fct.volume_drift"].passed)

    def test_missing_table_fails_instead_of_raising(self):
        conn = sqlite3.connect(":memory:")
        results = checks.run_checks(conn, DAY)
        self.assertTrue(all(not r.passed for r in results))
        self.assertIn("check could not run", results[0].detail)

    def test_duplicate_rows_fail_precision(self):
        rows = good_rows() + [good_rows()[0]]
        conn = build(rows, good_facts())
        self.assertFalse(by_name(checks.run_checks(conn, DAY))["stg.unique_per_source"].passed)

    def test_gate_returns_failed_subset(self):
        conn = build(good_rows(currency="XYZ"), good_facts(), [("S0", "a", "USD"), ("S1", "a", "USD"), ("S2", "b", "USD")])
        ok, failed = checks.gate(checks.run_checks(conn, DAY))
        self.assertFalse(ok)
        self.assertEqual([f.name for f in failed], ["stg.currency_allowed"])


if __name__ == "__main__":
    unittest.main()