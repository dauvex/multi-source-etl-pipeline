"""Logging setup.

Every stage writes one JSON line per event so a run can be grepped, shipped to
a log store, or diffed against yesterday. Plain `logging` underneath, no
third-party formatter.
"""
from __future__ import annotations

import json
import logging
import sys
from datetime import datetime, timezone

LOGGER_NAME = "etl"


class JsonLineFormatter(logging.Formatter):
    """One JSON object per record, with the exception text kept short."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "level": record.levelname.lower(),
            "stage": getattr(record, "stage", record.name),
            "msg": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["error"] = self.formatException(record.exc_info).splitlines()[-1]
        return json.dumps(payload, ensure_ascii=False)


def get_logger(stage: str = "run", level: int = logging.INFO, stream=None) -> logging.LoggerAdapter:
    """Logger that tags every record with a stage and accepts a `fields` dict."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if not any(isinstance(h.formatter, JsonLineFormatter) for h in logger.handlers):
        handler = logging.StreamHandler(stream or sys.stderr)
        handler.setFormatter(JsonLineFormatter())
        logger.addHandler(handler)
    logger.propagate = False
    return _StageAdapter(logger, {"stage": stage})


class _StageAdapter(logging.LoggerAdapter):
    def process(self, msg, kwargs):
        fields = kwargs.pop("fields", None)
        extra = kwargs.setdefault("extra", {})
        extra.setdefault("stage", self.extra.get("stage", "run"))
        if fields:
            extra["fields"] = fields
        return msg, kwargs


def stage_event(logger: logging.LoggerAdapter, stage: str, msg: str, **fields) -> None:
    """Convenience wrapper so callers do not repeat `extra=` plumbing."""
    logger.info(msg, extra={"stage": stage, "fields": fields})