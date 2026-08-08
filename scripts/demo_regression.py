#!/usr/bin/env python3
"""Reproducible regression demo against the committed baseline.

Runs category-only evaluation using ``prompts/v1_degraded.yaml`` and compares
results to ``baselines/v1_baseline.json``.

You introduce the degradation in ``v1_degraded.yaml`` yourself (the committed
copy starts as an exact clone of ``v1.yaml``). Until you change it, this script
should report no regression.

Usage (from repo root, with venv active and OPENAI_API_KEY set)::

    python scripts/demo_regression.py

Equivalent two-command sequence::

    python -m llm_regression_detector.eval.runner \\
      --prompt-version v1_degraded \\
      --baseline baselines/v1_baseline.json \\
      --no-summary-score

Exit codes match the eval runner: 0 = pass, 1 = fail / regression / setup error.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running without editable install if needed.
_REPO_ROOT = Path(__file__).resolve().parents[1]
_SRC = _REPO_ROOT / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from llm_regression_detector.eval.reporting import load_json
from llm_regression_detector.eval.runner import main as eval_main


def _print_baseline_snapshot(baseline_path: Path) -> None:
    """Print before metrics from the committed baseline file."""
    baseline = load_json(baseline_path)
    print("BEFORE (committed baseline)")
    print(f"  path               : {baseline_path}")
    print(f"  timestamp          : {baseline.get('timestamp', 'n/a')}")
    print(f"  prompt_version     : {baseline.get('prompt_version', 'n/a')}")
    print(f"  model              : {baseline.get('model_name', 'n/a')}")
    print(f"  category accuracy  : {baseline.get('category_accuracy_pct', 'n/a')}%")
    print(f"  avg summary score  : {baseline.get('average_summary_score', 'n/a')}")
    print(f"  correct categories : {baseline.get('correct_categories', 'n/a')}"
          f" / {baseline.get('total_cases', 'n/a')}")
    print()
    print("AFTER (this run — degraded prompt, category-only scoring)")
    print("  (full report printed by the eval runner below)")
    print()


def main() -> int:
    """Run degraded-prompt eval vs committed v1 baseline."""
    baseline_path = _REPO_ROOT / "baselines" / "v1_baseline.json"

    print("=" * 60)
    print("Regression demo")
    print("=" * 60)
    print("Prompt file : prompts/v1_degraded.yaml  (--prompt-version v1_degraded)")
    print(f"Baseline    : {baseline_path.relative_to(_REPO_ROOT)}  (committed, good run)")
    print("Scoring     : category only (--no-summary-score)")
    print()
    print("Edit src/llm_regression_detector/prompts/v1_degraded.yaml to introduce")
    print("a realistic prompt regression, then re-run this script.")
    print("Until you change it, expect no regression (copy of v1).")
    print("=" * 60)
    print()

    if not baseline_path.is_file():
        print(f"Baseline not found: {baseline_path}", file=sys.stderr)
        return 1

    try:
        _print_baseline_snapshot(baseline_path)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"Could not read baseline: {exc}", file=sys.stderr)
        return 1

    argv = [
        "--prompt-version",
        "v1_degraded",
        "--baseline",
        str(baseline_path),
        "--no-summary-score",
        # Match CI-style gate for the demo; baseline comparison still runs.
        "--min-category-accuracy",
        "90",
    ]
    return eval_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
