"""Source readers. Deliberately dependency-free so the demo runs anywhere."""
from __future__ import annotations

import csv
import json
import urllib.request
from pathlib import Path


def read_csv(path: str | Path) -> list[dict]:
    """Read a flat CSV export into a list of dicts (all values stay strings)."""
    with open(path, newline="", encoding="utf-8") as fh:
        return [dict(row) for row in csv.DictReader(fh)]


def read_jsonl(path: str | Path) -> list[dict]:
    """Read newline-delimited JSON, skipping blank lines."""
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def read_http_json(url: str, timeout: int = 10) -> list[dict]:
    """Fetch a JSON array over HTTP. Used by the API source; not hit in tests."""
    req = urllib.request.Request(url, headers={"User-Agent": "etl-demo/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if isinstance(payload, dict):
        return payload.get("items", [])
    return payload
