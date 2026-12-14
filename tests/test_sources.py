"""Source readers, format detection and key extraction."""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.config import SourceSpec              # noqa: E402
from core.errors import SourceError             # noqa: E402
from ingestion import detect, sources           # noqa: E402
from ingestion.landing import natural_key       # noqa: E402


class SourcesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, name: str, text: str, encoding: str = "utf-8") -> Path:
        path = self.dir / name
        path.write_text(text, encoding=encoding)
        return path

    def test_csv_strips_bom(self):
        path = self.touch("a.csv", "\ufeffsku,price\nS1,9\n")
        rows = sources.read_csv(path)
        self.assertEqual(rows, [{"sku": "S1", "price": "9"}])

    def test_csv_missing_column_raises(self):
        path = self.touch("b.csv", "sku,price\nS1,9\n")
        with self.assertRaises(ValueError):
            sources.read_csv(path, columns=["sku", "currency"])

    def test_jsonl_skips_blank_lines(self):
        path = self.touch("a.jsonl", '{"sku":"S1"}\n\n{"sku":"S2"}\n')
        self.assertEqual([r["sku"] for r in sources.read_jsonl(path)], ["S1", "S2"])

    def test_lenient_jsonl_reports_bad_lines(self):
        path = self.touch("c.jsonl", '{"sku":"S1"}\n{oops}\n{"sku":"S2"}\n')
        rows, errors = sources.read_jsonl_lenient(path)
        self.assertEqual(len(rows), 2)
        self.assertEqual(len(errors), 1)
        self.assertIn("line 2", errors[0])

    def test_json_array_and_wrapped_object(self):
        array = self.touch("a.json", '[{"sku":"S1"}]')
        wrapped = self.touch("b.json", '{"items":[{"sku":"S2"}]}')
        self.assertEqual(sources.read_json(array)[0]["sku"], "S1")
        self.assertEqual(sources.read_json(wrapped)[0]["sku"], "S2")

    def test_json_wrong_shape_raises(self):
        path = self.touch("c.json", '{"rows":[{"sku":"S1"}]}')
        with self.assertRaises(ValueError):
            sources.read_json(path)

    def test_gzip_jsonl(self):
        path = self.dir / "d.jsonl.gz"
        with open(path, "wb") as raw:
            raw.write(gzip.compress(b'{"sku":"S9"}\n'))
        self.assertEqual(sources.read_jsonl(path)[0]["sku"], "S9")

    def test_count_rows_ignores_blanks(self):
        path = self.touch("e.jsonl", '{"a":1}\n\n{"a":2}\n')
        self.assertEqual(sources.count_rows(path), 2)

    def test_detect_by_suffix_and_sniff(self):
        self.assertEqual(detect.detect_format("feed.ndjson"), "jsonl")
        self.assertEqual(detect.detect_format("feed.tsv"), "csv")
        path = self.touch("feed.bin", '{"sku":"S1"}\n')
        self.assertEqual(detect.detect_format(path), "jsonl")
        path2 = self.touch("feed2.bin", "sku,price\nS1,9\n")
        self.assertEqual(detect.detect_format(path2), "csv")

    def test_load_records_optional_missing_returns_empty(self):
        spec = SourceSpec("optional", "nope.csv", "csv", ("sku",), required=False)
        self.assertEqual(detect.load_records(spec, self.dir), [])

    def test_load_records_required_missing_raises(self):
        spec = SourceSpec("required", "nope.csv", "csv", ("sku",), required=True)
        with self.assertRaises(SourceError) as ctx:
            detect.load_records(spec, self.dir)
        self.assertFalse(ctx.exception.retryable)

    def test_load_records_uses_configured_format(self):
        self.touch("feed.txt", '{"sku":"S1","price":3}\n')
        spec = SourceSpec("partner", "feed.txt", "jsonl", ("sku",))
        self.assertEqual(detect.load_records(spec, self.dir)[0]["price"], 3)

    def test_extract_key_prefers_configured_order(self):
        record = {"sku": " s1 ", "id": "x"}
        self.assertEqual(detect.extract_key(record, ("sku",)), "S1")
        self.assertEqual(detect.extract_key(record, ("id", "sku")), "X")
        self.assertIsNone(detect.extract_key({"name": "y"}, ("sku",)))

    def test_natural_key_default_candidates(self):
        self.assertEqual(natural_key({"product_id": "p1"}), "P1")
        self.assertIsNone(natural_key({"other": "p1"}))


if __name__ == "__main__":
    unittest.main()