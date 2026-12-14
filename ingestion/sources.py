"""Source readers. Deliberately dependency-free so the demo runs anywhere.

Everything here returns `list[dict]`. Values stay as strings or as whatever the
JSON document held; typing happens in the staging layer, not at the edge, so a
malformed price is visible to the quality gate instead of exploding the loader.
"""
from __future__ import annotations

import csv
import gzip
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_USER_AGENT = "etl-demo/1.0 (+https://github.com/dauvex)"


def _open_text(path: str | Path, encoding: str = "utf-8-sig"):
    """Open plain or gzipped text. utf-8-sig strips the BOM Excel exports add."""
    path = Path(path)
    if path.suffix.lower() == ".gz":
        return gzip.open(path, "rt", encoding=encoding, newline="")
    return open(path, encoding=encoding, newline="")


def read_csv(path: str | Path, columns: list[str] | None = None) -> list[dict]:
    """Read a flat CSV export into a list of dicts (all values stay strings)."""
    with _open_text(path) as fh:
        reader = csv.DictReader(fh)
        if columns:
            missing = set(columns) - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"missing columns in {path}: {', '.join(sorted(missing))}")
        return [dict(row) for row in reader]


def read_jsonl(path: str | Path) -> list[dict]:
    """Read newline-delimited JSON, skipping blank lines."""
    out = []
    with _open_text(path) as fh:
        for line in fh:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def read_jsonl_lenient(path: str | Path) -> tuple[list[dict], list[str]]:
    """Same as `read_jsonl` but bad lines are reported instead of raised.

    Used when a partner feed is known to occasionally truncate a line; one bad
    record should not cost the whole night's load.
    """
    records: list[dict] = []
    errors: list[str] = []
    with _open_text(path) as fh:
        for number, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                errors.append(f"line {number}: {exc.msg}")
    return records, errors


def read_json(path: str | Path) -> list[dict]:
    """Read a JSON document that is either an array or `{"items": [...]}`."""
    with _open_text(path) as fh:
        payload = json.load(fh)
    if isinstance(payload, dict):
        if "items" in payload:
            items = payload["items"]
            if not isinstance(items, list):
                raise ValueError(f"{path}: 'items' must be a list")
            return items
        if not payload:
            return []
        keys = ", ".join(sorted(payload)[:5])
        raise ValueError(f"{path}: expected an array or an object with 'items', got keys: {keys}")
    if not isinstance(payload, list):
        raise ValueError(f"{path}: expected an array or an object with 'items'")
    return payload


def read_http_json(
    url: str,
    timeout: int = 10,
    retries: int = 2,
    backoff: float = 1.5,
    user_agent: str = DEFAULT_USER_AGENT,
) -> list[dict]:
    """Fetch a JSON array over HTTP, retrying on 429 and 5xx.

    Not exercised in the test suite (no network in CI); the retry policy mirrors
    the one in the scraper repo so both behave the same way in production.
    """
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        request = urllib.request.Request(url, headers={"User-Agent": user_agent})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code != 429 and exc.code < 500:
                raise
            if attempt < retries:
                time.sleep(backoff ** attempt)
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(backoff ** attempt)
    else:
        raise OSError(f"GET {url} failed after {retries + 1} attempts: {last_error}")

    if isinstance(payload, dict):
        return payload.get("items", [])
    return payload


def count_rows(path: str | Path) -> int:
    """Cheap line count for a dry run, no parsing."""
    with _open_text(path) as fh:
        return sum(1 for line in fh if line.strip())