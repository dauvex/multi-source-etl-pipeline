"""Exception types.

The pipeline has three ways to fail and they are handled differently:

* `SourceError`   — a feed is missing or unreadable. Retryable, the run stops early.
* `GateBlocked`   — data loaded but a quality check failed. The gold layer is
                    restored and the caller decides whether to alert.
* `ConfigError`   — the settings file is wrong. Never retryable.
"""
from __future__ import annotations


class PipelineError(Exception):
    """Base class so callers can catch everything this package raises."""


class SourceError(PipelineError):
    def __init__(self, source: str, detail: str, *, retryable: bool = True):
        super().__init__(f"{source}: {detail}")
        self.source = source
        self.detail = detail
        self.retryable = retryable


class GateBlocked(PipelineError):
    def __init__(self, failed: list[str], detail: str = ""):
        super().__init__(f"quality gate blocked publish: {', '.join(failed) or 'unknown'}")
        self.failed = failed
        self.detail = detail


class ConfigError(PipelineError):
    pass