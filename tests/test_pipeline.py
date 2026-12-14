"""End-to-end tests on a temporary warehouse."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quality import checks                        # noqa: E402
from scripts.run_local import run                 # noqa: E402


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "wh.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_pipeline_publishes_and_passes_checks(self):
        result = run(self.db)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["inserted"], 10)          # 6 csv + 4 jsonl
        self.assertTrue(all(c["passed"] for c in result["checks"]))

    def test_rerun_is_idempotent(self):
        first = run(self.db)
        second = run(self.db)
        self.assertEqual(first["inserted"], 10)
        self.assertEqual(second["inserted"], 0)           # nothing new landed
        self.assertEqual(second["skipped"], 10)
        self.assertEqual(len(second["checks"]), len(first["checks"]))

    def test_gate_blocks_on_bad_price(self):
        import sqlite3

        conn = sqlite3.connect(":memory:")
        conn.executescript(
            "CREATE TABLE stg_products (ingest_date TEXT, source TEXT, sku TEXT,"
            " name_norm TEXT, price REAL, currency TEXT, payload TEXT);"
            "CREATE TABLE dim_product (sku TEXT, name_norm TEXT, currency TEXT);"
            "CREATE TABLE fct_price_daily (ingest_date TEXT, sku TEXT, avg_price REAL, observations INT);"
        )
        conn.execute("INSERT INTO stg_products VALUES ('2026-12-13','x','S1','n',-5,'USD','{}')")
        conn.execute("INSERT INTO fct_price_daily VALUES ('2026-12-13','S1',999999,1)")
        results = checks.run_checks(conn, "2026-12-13")
        ok, failed = checks.gate(results)
        self.assertFalse(ok)
        self.assertTrue({f.name for f in failed} >= {"stg.price_positive", "fct.price_in_range"})


if __name__ == "__main__":
    unittest.main()
