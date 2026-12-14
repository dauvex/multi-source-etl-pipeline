"""Render a run as Markdown or CSV.

The audience is whoever opens the repo or the nightly message: a table of what
ran, what passed, and what it cost in rows. No templating engine.
"""
from __future__ import annotations

import csv
import io
from typing import Iterable

from .checks import CheckResult


def _status(passed: bool) -> str:
    return "pass" if passed else "FAIL"


def checks_markdown(results: Iterable[CheckResult], title: str = "Quality gate") -> str:
    rows = list(results)
    passed = sum(1 for r in rows if r.passed)
    lines = [f"### {title}", "", f"{passed}/{len(rows)} checks passed.", ""]
    lines.append("| Check | Result | Detail |")
    lines.append("|---|---|---|")
    for r in rows:
        lines.append(f"| `{r.name}` | {_status(r.passed)} | {r.detail} |")
    return "\n".join(lines)


def run_markdown(record, title: str = "Pipeline run") -> str:
    """Full report for one `RunRecord`."""
    lines = [
        f"## {title} {record.run_id}",
        "",
        f"- day: `{record.run_day}`",
        f"- status: **{record.status}**",
        f"- rows inserted / skipped: {record.inserted} / {record.skipped}",
        f"- duration: {record.duration_ms} ms",
    ]
    if record.sources:
        detail = ", ".join(f"{name}={count}" for name, count in sorted(record.sources.items()))
        lines.append(f"- per source: {detail}")
    if record.notes:
        lines.extend(["", "Notes:"] + [f"- {note}" for note in record.notes])
    lines.extend(["", checks_markdown(record.checks)])
    return "\n".join(lines)


def checks_csv(results: Iterable[CheckResult]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["check", "passed", "detail"])
    for r in results:
        writer.writerow([r.name, int(r.passed), r.detail])
    return buffer.getvalue()