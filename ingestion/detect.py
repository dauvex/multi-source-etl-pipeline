"""Feed detection and uniform loading.

`run_local` should not care whether a feed is CSV, JSONL or an HTTP endpoint.
This module turns a `SourceSpec` into a list of dicts, or raises `SourceError`
with enough context to tell an operator which feed broke.
"""
from __future__ import annotations

from pathlib import Path

from core.config import SourceSpec
from core.errors import SourceError

from . import sources

SUFFIX_TO_FORMAT = {
    ".csv": "csv",
    ".tsv": "csv",
    ".jsonl": "jsonl",
    ".ndjson": "jsonl",
    ".json": "json",
}


def detect_format(path: str | Path) -> str:
    """Guess from the suffix; fall back to sniffing the first non-empty line."""
    path = Path(path)
    by_suffix = SUFFIX_TO_FORMAT.get(path.suffix.lower())
    if by_suffix:
        return by_suffix
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                if line.startswith("{") or line.startswith("["):
                    return "jsonl"
                if "," in line:
                    return "csv"
                break
    except OSError as exc:
        raise SourceError(str(path), f"unreadable: {exc}") from exc
    return "csv"


def extract_key(record: dict, key_columns: tuple[str, ...]) -> str | None:
    """First non-empty key column, upper-cased so ' sku1' and 'SKU1' collide."""
    for column in key_columns:
        value = record.get(column)
        if value not in (None, ""):
            return str(value).strip().upper()
    return None


def load_records(spec: SourceSpec, base_dir: str | Path) -> list[dict]:
    """Read one feed. Missing optional feeds return an empty list, not an error."""
    if spec.format == "http_json":
        try:
            return sources.read_http_json(spec.path)
        except OSError as exc:
            if spec.required:
                raise SourceError(spec.name, f"http fetch failed: {exc}") from exc
            return []

    path = Path(base_dir) / spec.path
    if not path.exists():
        if spec.required:
            raise SourceError(spec.name, f"missing file {path}", retryable=False)
        return []

    fmt = spec.format or detect_format(path)
    try:
        if fmt == "csv":
            return sources.read_csv(path)
        if fmt == "jsonl":
            return sources.read_jsonl(path)
        if fmt == "json":
            return sources.read_json(path)
    except (OSError, ValueError) as exc:
        raise SourceError(spec.name, f"{fmt} read failed: {exc}") from exc
    raise SourceError(spec.name, f"unsupported format {fmt!r}", retryable=False)