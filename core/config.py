"""Settings loading with built-in defaults.

A run is driven by `config/pipeline.json`. Anything absent from the file falls
back to the defaults below, so a partial config is valid and the demo keeps
working with no config at all.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

from .errors import ConfigError

KNOWN_FORMATS = ("csv", "jsonl", "json", "http_json")
DEFAULT_CONFIG_PATH = Path("config") / "pipeline.json"


@dataclass(frozen=True)
class SourceSpec:
    """One upstream feed."""

    name: str
    path: str
    format: str = "csv"
    key_columns: tuple[str, ...] = ("sku",)
    required: bool = True

    def __post_init__(self) -> None:
        if self.format not in KNOWN_FORMATS:
            raise ConfigError(f"source {self.name!r}: unknown format {self.format!r}")
        if not self.key_columns:
            raise ConfigError(f"source {self.name!r}: key_columns must not be empty")


@dataclass(frozen=True)
class Thresholds:
    """Numbers the quality gate compares against."""

    price_min: float = 0.0
    price_max: float = 100_000.0
    max_null_ratio: float = 0.0
    min_rows: int = 1
    volume_drift_ratio: float = 0.6
    allowed_currencies: tuple[str, ...] = ("USD", "EUR", "GBP", "CNY", "JPY")

    def __post_init__(self) -> None:
        if self.price_min >= self.price_max:
            raise ConfigError("thresholds: price_min must be below price_max")
        if not 0 <= self.max_null_ratio <= 1:
            raise ConfigError("thresholds: max_null_ratio must be between 0 and 1")
        if not 0 <= self.volume_drift_ratio <= 1:
            raise ConfigError("thresholds: volume_drift_ratio must be between 0 and 1")
        if self.min_rows < 0:
            raise ConfigError("thresholds: min_rows must not be negative")
        if not self.allowed_currencies:
            raise ConfigError("thresholds: allowed_currencies must not be empty")


DEFAULT_SOURCES = (
    SourceSpec("storefront_csv", "products_export.csv", "csv", ("sku",)),
    SourceSpec("partner_feed", "price_feed.jsonl", "jsonl", ("sku", "id")),
)


@dataclass(frozen=True)
class Settings:
    root: Path
    warehouse: Path
    sample_dir: Path
    run_log_dir: Path
    sources: tuple[SourceSpec, ...] = field(default_factory=lambda: DEFAULT_SOURCES)
    thresholds: Thresholds = field(default_factory=Thresholds)
    dry_run: bool = False

    def with_overrides(self, **kwargs) -> "Settings":
        return replace(self, **kwargs)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _as_tuple(value) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value)
    raise ConfigError(f"expected a string or list, got {type(value).__name__}")


def load_settings(path: str | Path | None = None, root: str | Path | None = None) -> Settings:
    """Merge the JSON config over the defaults.

    A missing config file is not an error - the defaults are the demo config.
    """
    root_path = Path(root).resolve() if root else _repo_root()
    cfg_path = Path(path) if path else root_path / DEFAULT_CONFIG_PATH

    raw: dict = {}
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigError(f"{cfg_path}: not valid JSON ({exc})") from exc
        if not isinstance(raw, dict):
            raise ConfigError(f"{cfg_path}: top level must be an object")

    unknown = set(raw) - {"warehouse", "sample_dir", "run_log_dir", "sources", "thresholds", "dry_run"}
    if unknown:
        raise ConfigError(f"unknown config keys: {', '.join(sorted(unknown))}")

    sources_raw = raw.get("sources")
    if sources_raw is None:
        sources = DEFAULT_SOURCES
    else:
        if not isinstance(sources_raw, list) or not sources_raw:
            raise ConfigError("sources must be a non-empty list")
        sources = tuple(
            SourceSpec(
                name=item["name"],
                path=item["path"],
                format=item.get("format", "csv"),
                key_columns=_as_tuple(item.get("key_columns", ("sku",))),
                required=bool(item.get("required", True)),
            )
            for item in sources_raw
        )

    th_raw = raw.get("thresholds") or {}
    if not isinstance(th_raw, dict):
        raise ConfigError("thresholds must be an object")
    thresholds = Thresholds(
        price_min=float(th_raw.get("price_min", Thresholds.price_min)),
        price_max=float(th_raw.get("price_max", Thresholds.price_max)),
        max_null_ratio=float(th_raw.get("max_null_ratio", Thresholds.max_null_ratio)),
        min_rows=int(th_raw.get("min_rows", Thresholds.min_rows)),
        volume_drift_ratio=float(th_raw.get("volume_drift_ratio", Thresholds.volume_drift_ratio)),
        allowed_currencies=_as_tuple(
            th_raw.get("allowed_currencies", Thresholds.allowed_currencies)
        ),
    )

    return Settings(
        root=root_path,
        warehouse=root_path / raw.get("warehouse", "build/warehouse.db"),
        sample_dir=root_path / raw.get("sample_dir", "data/sample"),
        run_log_dir=root_path / raw.get("run_log_dir", "runs"),
        sources=sources,
        thresholds=thresholds,
        dry_run=bool(raw.get("dry_run", False)),
    )