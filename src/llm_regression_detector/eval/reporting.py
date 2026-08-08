"""Persist evaluation reports and baselines as JSON."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> datetime:
    """Return the current UTC time (timezone-aware)."""
    return datetime.now(timezone.utc)


def format_report_timestamp(when: datetime | None = None) -> str:
    """Filename-safe timestamp, e.g. ``2026-08-08_22-45-00``."""
    moment = when or utc_now()
    return moment.strftime("%Y-%m-%d_%H-%M-%S")


def save_json(path: str | Path, payload: dict[str, Any]) -> Path:
    """Write ``payload`` as pretty-printed JSON, creating parent dirs."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out


def load_json(path: str | Path) -> dict[str, Any]:
    """Load a JSON object from disk.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the content is not a JSON object.
    """
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"JSON file not found: {file_path}")

    raw = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Expected a JSON object in {file_path}")
    return raw


def save_evaluation_report(
    summary: dict[str, Any],
    reports_dir: str | Path,
    *,
    when: datetime | None = None,
) -> Path:
    """Save a full evaluation summary under ``reports/eval_<timestamp>.json``."""
    moment = when or utc_now()
    filename = f"eval_{format_report_timestamp(moment)}.json"
    path = Path(reports_dir) / filename
    return save_json(path, summary)


def default_baseline_path(
    baselines_dir: str | Path,
    prompt_version: str,
) -> Path:
    """Return ``baselines/<prompt_version>_baseline.json``."""
    safe_version = prompt_version.replace("/", "_").replace("\\", "_")
    return Path(baselines_dir) / f"{safe_version}_baseline.json"


def save_baseline(
    summary: dict[str, Any],
    baselines_dir: str | Path,
    *,
    prompt_version: str | None = None,
) -> Path:
    """Save the current evaluation summary as the prompt-version baseline."""
    version = prompt_version or str(summary.get("prompt_version", "unknown"))
    path = default_baseline_path(baselines_dir, version)
    # Baseline is the report without ephemeral regression comparison.
    baseline_payload = {
        key: value
        for key, value in summary.items()
        if key not in {"regression", "report_path", "baseline_path"}
    }
    baseline_payload["is_baseline"] = True
    return save_json(path, baseline_payload)
