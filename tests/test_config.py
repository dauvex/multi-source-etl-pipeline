"""Configuration loading and validation."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import Thresholds, load_settings  # noqa: E402
from core.errors import ConfigError                # noqa: E402


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, payload) -> Path:
        path = self.dir / "cfg.json"
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        return path

    def test_repo_config_loads(self):
        settings = load_settings()
        self.assertEqual([s.name for s in settings.sources], ["storefront_csv", "partner_feed"])
        self.assertEqual(settings.thresholds.price_max, 100_000)
        self.assertEqual(settings.sources[1].key_columns, ("sku", "id"))

    def test_missing_file_falls_back_to_defaults(self):
        settings = load_settings(path=self.dir / "nope.json", root=self.dir)
        self.assertEqual(len(settings.sources), 2)
        self.assertEqual(settings.warehouse, self.dir / "build" / "warehouse.db")

    def test_partial_override_keeps_other_defaults(self):
        path = self.write({"warehouse": "tmp/x.db", "thresholds": {"price_max": 500}})
        settings = load_settings(path=path, root=self.dir)
        self.assertEqual(settings.warehouse, self.dir / "tmp" / "x.db")
        self.assertEqual(settings.thresholds.price_max, 500)
        self.assertEqual(settings.thresholds.min_rows, 1)
        self.assertEqual(len(settings.sources), 2)

    def test_unknown_key_rejected(self):
        path = self.write({"warehouse": "x.db", "retries": 3})
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_broken_json_rejected(self):
        path = self.write("{ not json")
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_empty_source_list_rejected(self):
        path = self.write({"sources": []})
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_unknown_source_format_rejected(self):
        path = self.write({"sources": [{"name": "x", "path": "x.parquet", "format": "parquet"}]})
        with self.assertRaises(ConfigError):
            load_settings(path=path, root=self.dir)

    def test_threshold_bounds_validated(self):
        with self.assertRaises(ConfigError):
            Thresholds(price_min=10, price_max=5)
        with self.assertRaises(ConfigError):
            Thresholds(max_null_ratio=1.5)
        with self.assertRaises(ConfigError):
            Thresholds(allowed_currencies=())

    def test_string_field_accepts_scalar(self):
        path = self.write({"sources": [{"name": "x", "path": "a.csv", "key_columns": "id"}]})
        settings = load_settings(path=path, root=self.dir)
        self.assertEqual(settings.sources[0].key_columns, ("id",))


if __name__ == "__main__":
    unittest.main()