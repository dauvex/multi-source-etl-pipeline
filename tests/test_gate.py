"""The gold-layer snapshot and the publish gate."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core import gate                # noqa: E402
from core.errors import GateBlocked  # noqa: E402

DDL = (
    "CREATE TABLE dim_product (sku TEXT, name_norm TEXT);"
    "CREATE TABLE fct_price_daily (ingest_date TEXT, sku TEXT, avg_price REAL);"
)


class GateTest(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.executescript(DDL)
        self.conn.execute("INSERT INTO dim_product VALUES ('S1','older bottle')")
        self.conn.execute("INSERT INTO fct_price_daily VALUES ('2026-12-09','S1',10)")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def gold(self):
        return (
            [tuple(r) for r in self.conn.execute("SELECT * FROM dim_product ORDER BY sku")],
            [tuple(r) for r in self.conn.execute("SELECT * FROM fct_price_daily ORDER BY ingest_date")],
        )

    def test_snapshot_copies_existing_tables(self):
        kept = gate.snapshot(self.conn)
        self.assertEqual(kept, ["dim_product", "fct_price_daily"])
        count = self.conn.execute("SELECT COUNT(*) FROM _backup_dim_product").fetchone()[0]
        self.assertEqual(count, 1)

    def test_snapshot_skips_missing_tables(self):
        conn = sqlite3.connect(":memory:")
        self.assertEqual(gate.snapshot(conn), [])
        conn.close()

    def test_failed_gate_restores_previous_gold(self):
        before = self.gold()
        gate.snapshot(self.conn)
        self.conn.execute("DELETE FROM dim_product")
        self.conn.execute("INSERT INTO fct_price_daily VALUES ('2026-12-10','S9',99)")
        self.conn.commit()

        with self.assertRaises(GateBlocked) as ctx:
            gate.enforce(self.conn, False, ["fct.volume_drift"])
        self.assertIn("fct.volume_drift", ctx.exception.failed)
        self.assertEqual(self.gold(), before)
        leftovers = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE '_backup_%'"
        ).fetchall()
        self.assertEqual(leftovers, [])

    def test_passing_gate_keeps_new_gold_and_drops_snapshots(self):
        gate.snapshot(self.conn)
        self.conn.execute("INSERT INTO dim_product VALUES ('S2','mug')")
        self.conn.commit()
        restored = gate.enforce(self.conn, True, [])
        self.assertEqual(restored, [])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM dim_product").fetchone()[0], 2
        )
        self.assertEqual(
            self.conn.execute("SELECT name FROM sqlite_master WHERE name LIKE '_backup_%'").fetchall(),
            [],
        )

    def test_restore_without_snapshot_is_a_noop(self):
        self.assertEqual(gate.restore(self.conn), [])

    def test_enforce_without_snapshot_still_raises(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript(DDL)
        with self.assertRaises(GateBlocked):
            gate.enforce(conn, False, ["x"])
        conn.close()


if __name__ == "__main__":
    unittest.main()