"""Golden-dataset evaluation runner for the email classifier.

Phase 2:
  - exact category match
  - LLM-as-judge summary scores (1–5)
  - JSON reports under reports/
  - baseline save + regression comparison
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from openai import OpenAI

from llm_regression_detector.eval.regression import compare_to_baseline
from llm_regression_detector.eval.reporting import (
    default_baseline_path,
    load_json,
    save_baseline,
    save_evaluation_report,
    save_json,
    utc_now,
)
from llm_regression_detector.eval.scoring import DEFAULT_JUDGE_MODEL, score_summary
from llm_regression_detector.feature.classifier import classify_email
from llm_regression_detector.models.schemas import PromptConfig

# Project root: .../llm-regression-detector
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_GOLDEN_PATH = _PROJECT_ROOT / "data" / "golden" / "v1.json"
_DEFAULT_PROMPTS_DIR = (
    _PROJECT_ROOT / "src" / "llm_regression_detector" / "prompts"
)
_DEFAULT_PROMPT_PATH = _DEFAULT_PROMPTS_DIR / "v1.yaml"
_DEFAULT_REPORTS_DIR = _PROJECT_ROOT / "reports"
_DEFAULT_BASELINES_DIR = _PROJECT_ROOT / "baselines"


def resolve_prompt_path(
    prompt_path: str | Path | None = None,
    prompt_version: str | None = None,
) -> Path:
    """Resolve which prompt YAML to load.

    If ``prompt_version`` is set (e.g. ``v1`` or ``v1_degraded``), load
    ``prompts/<prompt_version>.yaml`` from the package prompts directory.
    Otherwise use ``prompt_path`` (default: prompts/v1.yaml).

    ``--prompt-version`` wins when both are provided.
    """
    if prompt_version:
        stem = prompt_version.strip()
        if stem.endswith(".yaml") or stem.endswith(".yml"):
            stem = Path(stem).stem
        candidate = _DEFAULT_PROMPTS_DIR / f"{stem}.yaml"
        if not candidate.is_file():
            raise FileNotFoundError(
                f"No prompt file for version {prompt_version!r}: {candidate}"
            )
        return candidate
    return Path(prompt_path) if prompt_path is not None else _DEFAULT_PROMPT_PATH


def load_golden_dataset(path: str | Path) -> list[dict[str, Any]]:
    """Load golden evaluation cases from a JSON dataset file.

    Expects a document shaped like::

        {"version": "...", "cases": [ {...}, ... ]}

    Args:
        path: Path to the golden dataset JSON file.

    Returns:
        List of case dictionaries.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file is not valid JSON or has no cases list.
    """
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise FileNotFoundError(f"Golden dataset not found: {dataset_path}")

    try:
        raw = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in golden dataset: {dataset_path}") from exc

    if not isinstance(raw, dict) or "cases" not in raw:
        raise ValueError(
            f"Golden dataset must be an object with a 'cases' key: {dataset_path}"
        )

    cases = raw["cases"]
    if not isinstance(cases, list):
        raise ValueError(f"'cases' must be a list: {dataset_path}")

    return cases


def load_prompt_config(path: str | Path) -> PromptConfig:
    """Load and validate a versioned prompt YAML file.

    Args:
        path: Path to a prompt YAML file (e.g. prompts/v1.yaml).

    Returns:
        Validated PromptConfig instance.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If YAML is invalid or fails PromptConfig validation.
    """
    prompt_path = Path(path)
    if not prompt_path.is_file():
        raise FileNotFoundError(f"Prompt config not found: {prompt_path}")

    try:
        raw = yaml.safe_load(prompt_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in prompt config: {prompt_path}") from exc

    if not isinstance(raw, dict):
        raise ValueError(f"Prompt config must be a mapping: {prompt_path}")

    try:
        return PromptConfig.model_validate(raw)
    except Exception as exc:  # pydantic ValidationError and similar
        raise ValueError(f"Prompt config validation failed: {exc}") from exc


def evaluate_single_case(
    case: dict[str, Any],
    prompt_config: PromptConfig,
    *,
    client: OpenAI | None = None,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    score_summaries: bool = True,
) -> dict[str, Any]:
    """Classify one golden case, score category match, and judge the summary.

    On failure (API errors, missing fields, etc.) the case is marked incorrect
    and ``error`` is set so the rest of the suite can continue.

    Args:
        case: Golden case with at least ``id``, ``email``, ``expected_category``,
            and ``expected_summary``.
        prompt_config: Prompt and model settings used for classification.
        client: Shared OpenAI client (optional).
        judge_model: Model used for LLM-as-judge summary scoring.
        score_summaries: When False, skip summary judging (category only).

    Returns:
        Result dict including category fields, summary_score, summary_rationale,
        and optional error.
    """
    case_id = str(case.get("id", "unknown"))
    expected_category = case.get("expected_category")
    expected_summary = case.get("expected_summary")
    email = case.get("email")

    base: dict[str, Any] = {
        "case_id": case_id,
        "expected_category": expected_category,
        "predicted_category": None,
        "category_correct": False,
        "expected_summary": expected_summary,
        "predicted_summary": None,
        "summary_score": None,
        "summary_rationale": None,
        "error": None,
    }

    if not email or not isinstance(email, str):
        base["error"] = "Case is missing a non-empty 'email' field"
        return base

    if expected_category is None:
        base["error"] = "Case is missing 'expected_category'"
        return base

    try:
        prediction = classify_email(email, prompt_config, client=client)
    except Exception as exc:  # noqa: BLE001 — keep suite running per case
        base["error"] = str(exc)
        return base

    base["predicted_category"] = prediction.category
    base["predicted_summary"] = prediction.summary
    base["category_correct"] = prediction.category == expected_category

    if (
        score_summaries
        and isinstance(expected_summary, str)
        and expected_summary.strip()
        and prediction.summary
    ):
        try:
            judgment = score_summary(
                expected_summary,
                prediction.summary,
                client=client,
                model=judge_model,
            )
            base["summary_score"] = judgment.score
            base["summary_rationale"] = judgment.rationale
        except Exception as exc:  # noqa: BLE001 — do not fail the whole case
            base["summary_score"] = None
            base["summary_rationale"] = None
            # Keep classification result; attach scoring error separately.
            base["summary_score_error"] = str(exc)

    return base


def _average_summary_score(results: list[dict[str, Any]]) -> float | None:
    """Mean of non-null summary scores, or None if none available."""
    scores = [
        float(r["summary_score"])
        for r in results
        if r.get("summary_score") is not None
    ]
    if not scores:
        return None
    return round(sum(scores) / len(scores), 3)


def run_evaluation(
    golden_path: str | Path,
    prompt_path: str | Path,
    *,
    client: OpenAI | None = None,
    judge_model: str = DEFAULT_JUDGE_MODEL,
    score_summaries: bool = True,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """Run the full golden-dataset evaluation.

    Args:
        golden_path: Path to golden dataset JSON.
        prompt_path: Path to prompt YAML.
        client: Optional shared OpenAI client.
        judge_model: Model for summary LLM-as-judge.
        score_summaries: Whether to run summary scoring.
        timestamp: Optional fixed run timestamp (UTC).

    Returns:
        Summary dict with metrics, per-case results, and failures.
    """
    cases = load_golden_dataset(golden_path)
    prompt_config = load_prompt_config(prompt_path)
    openai_client = client or OpenAI()
    run_at = timestamp or utc_now()

    results: list[dict[str, Any]] = [
        evaluate_single_case(
            case,
            prompt_config,
            client=openai_client,
            judge_model=judge_model,
            score_summaries=score_summaries,
        )
        for case in cases
    ]

    total = len(results)
    correct = sum(1 for r in results if r["category_correct"])
    accuracy = (correct / total * 100.0) if total else 0.0
    failed = [r for r in results if not r["category_correct"]]
    avg_summary = _average_summary_score(results)
    scored = sum(1 for r in results if r.get("summary_score") is not None)

    return {
        "timestamp": run_at.isoformat(),
        "prompt_version": prompt_config.version,
        "model_name": prompt_config.model_name,
        "judge_model": judge_model if score_summaries else None,
        "golden_path": str(Path(golden_path)),
        "prompt_path": str(Path(prompt_path)),
        "total_cases": total,
        "correct_categories": correct,
        "category_accuracy_pct": round(accuracy, 2),
        "average_summary_score": avg_summary,
        "summary_scores_count": scored,
        "failed_cases": failed,
        "results": results,
    }


def print_report(summary: dict[str, Any]) -> None:
    """Print a human-readable evaluation report to stdout."""
    print("=" * 60)
    print("LLM Regression Detector — Evaluation Report")
    print("=" * 60)
    print(f"Timestamp      : {summary.get('timestamp', 'n/a')}")
    print(f"Prompt version : {summary['prompt_version']}")
    print(f"Model          : {summary['model_name']}")
    if summary.get("judge_model"):
        print(f"Judge model    : {summary['judge_model']}")
    print(f"Golden dataset : {summary['golden_path']}")
    print(f"Prompt file    : {summary['prompt_path']}")
    if summary.get("report_path"):
        print(f"Report saved   : {summary['report_path']}")
    if summary.get("baseline_path"):
        print(f"Baseline file  : {summary['baseline_path']}")
    print("-" * 60)
    print(f"Total cases           : {summary['total_cases']}")
    print(f"Correct categories    : {summary['correct_categories']}")
    print(f"Category accuracy     : {summary['category_accuracy_pct']}%")
    if summary.get("min_category_accuracy") is not None:
        print(f"Pass threshold        : {summary['min_category_accuracy']}%")
    avg = summary.get("average_summary_score")
    scored = summary.get("summary_scores_count", 0)
    if avg is None:
        print("Average summary score : n/a (skipped or unavailable)")
    else:
        print(f"Average summary score : {avg} / 5  ({scored} scored)")
    print("-" * 60)

    failed: list[dict[str, Any]] = summary.get("failed_cases") or []
    if not failed:
        print("Category failures: none")
    else:
        print(f"Category failures ({len(failed)}):")
        for item in failed:
            print(f"\n  • {item['case_id']}")
            print(f"      expected : {item['expected_category']}")
            print(f"      predicted: {item['predicted_category']}")
            if item.get("error"):
                print(f"      error    : {item['error']}")
            else:
                print(f"      expected summary : {item['expected_summary']}")
                print(f"      predicted summary: {item['predicted_summary']}")
                if item.get("summary_score") is not None:
                    print(
                        f"      summary score    : {item['summary_score']}/5 "
                        f"— {item.get('summary_rationale') or ''}"
                    )

    regression = summary.get("regression")
    print("-" * 60)
    if regression is None:
        print("Baseline comparison : no baseline found (skipped)")
    elif not regression.get("has_regression"):
        print("Baseline comparison : OK — no regressions detected")
        ca = regression["category_accuracy"]
        print(
            f"  Accuracy : {ca['baseline']}% → {ca['current']}% "
            f"(Δ {ca['delta_pp']:+} pp)"
        )
        ss = regression["average_summary_score"]
        if ss.get("baseline") is not None and ss.get("current") is not None:
            print(
                f"  Summary  : {ss['baseline']} → {ss['current']} "
                f"(Δ {ss['delta']:+})"
            )
    else:
        print("*** REGRESSIONS DETECTED ***")
        for warning in regression.get("warnings") or []:
            print(f"  ! {warning}")
        newly = regression.get("newly_failed_cases") or []
        if newly:
            print("  Newly failed cases:")
            for item in newly:
                print(
                    f"    - {item['case_id']}: "
                    f"{item.get('reason')} "
                    f"(predicted={item.get('predicted_category')})"
                )

    print("=" * 60)


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI argument parser for the evaluation runner."""
    parser = argparse.ArgumentParser(
        description="Run golden-dataset evaluation and optional baseline compare.",
    )
    parser.add_argument(
        "golden_path",
        nargs="?",
        default=str(_DEFAULT_GOLDEN_PATH),
        help="Path to golden dataset JSON (default: data/golden/v1.json)",
    )
    parser.add_argument(
        "prompt_path",
        nargs="?",
        default=str(_DEFAULT_PROMPT_PATH),
        help="Path to prompt YAML (default: prompts/v1.yaml)",
    )
    parser.add_argument(
        "--prompt-version",
        default=None,
        metavar="VERSION",
        help=(
            "Load prompts/<VERSION>.yaml from the package prompts directory "
            "(e.g. v1, v1_degraded). Overrides the prompt_path argument when set."
        ),
    )
    parser.add_argument(
        "--save-baseline",
        action="store_true",
        help="Save this run as baselines/<prompt_version>_baseline.json",
    )
    parser.add_argument(
        "--baseline",
        dest="baseline_path",
        default=None,
        help="Baseline JSON to compare against (default: baselines/<version>_baseline.json)",
    )
    parser.add_argument(
        "--reports-dir",
        default=str(_DEFAULT_REPORTS_DIR),
        help="Directory for timestamped eval reports",
    )
    parser.add_argument(
        "--baselines-dir",
        default=str(_DEFAULT_BASELINES_DIR),
        help="Directory for baseline files",
    )
    parser.add_argument(
        "--no-summary-score",
        action="store_true",
        help="Skip LLM-as-judge summary scoring (category only)",
    )
    parser.add_argument(
        "--judge-model",
        default=DEFAULT_JUDGE_MODEL,
        help=f"Model for summary judging (default: {DEFAULT_JUDGE_MODEL})",
    )
    parser.add_argument(
        "--min-category-accuracy",
        type=float,
        default=93.0,
        metavar="PCT",
        help=(
            "Minimum category accuracy percentage required to pass "
            "(default: 93). CI workflow uses 90 explicitly."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entry: evaluate, save report, compare baseline, print summary.

    Exit codes:
        0 — accuracy meets threshold and no regressions
        1 — setup error, empty suite, accuracy below threshold, or regression
    """
    load_dotenv()
    args = build_arg_parser().parse_args(argv)

    try:
        prompt_path = resolve_prompt_path(
            prompt_path=args.prompt_path,
            prompt_version=args.prompt_version,
        )
        summary = run_evaluation(
            args.golden_path,
            prompt_path,
            judge_model=args.judge_model,
            score_summaries=not args.no_summary_score,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"Evaluation setup failed: {exc}", file=sys.stderr)
        return 1

    # Persist detailed JSON report.
    report_path = save_evaluation_report(summary, args.reports_dir)
    summary["report_path"] = str(report_path)
    summary["min_category_accuracy"] = args.min_category_accuracy

    # Resolve baseline path for this prompt version.
    auto_baseline = default_baseline_path(
        args.baselines_dir,
        str(summary["prompt_version"]),
    )
    baseline_path = Path(args.baseline_path) if args.baseline_path else auto_baseline
    summary["baseline_path"] = str(baseline_path)

    # Compare against baseline when present.
    if baseline_path.is_file():
        try:
            baseline = load_json(baseline_path)
            summary["regression"] = compare_to_baseline(summary, baseline)
            # Re-save report so the regression section is included on disk.
            save_json(report_path, summary)
        except (FileNotFoundError, ValueError) as exc:
            print(f"Warning: could not load baseline: {exc}", file=sys.stderr)
            summary["regression"] = None
    else:
        summary["regression"] = None

    if args.save_baseline:
        saved = save_baseline(summary, args.baselines_dir)
        summary["baseline_path"] = str(saved)
        print(f"Baseline saved: {saved}")

    print_report(summary)

    accuracy = float(summary.get("category_accuracy_pct") or 0.0)
    min_acc = float(args.min_category_accuracy)
    accuracy_ok = accuracy >= min_acc
    has_regression = bool(
        summary.get("regression") and summary["regression"].get("has_regression")
    )

    if not summary.get("total_cases"):
        print("Result: FAIL (no cases evaluated)", file=sys.stderr)
        return 1
    if not accuracy_ok:
        print(
            f"Result: FAIL (category accuracy {accuracy}% < {min_acc}% threshold)",
            file=sys.stderr,
        )
        return 1
    if has_regression:
        print("Result: FAIL (regressions detected vs baseline)", file=sys.stderr)
        return 1

    print(f"Result: PASS (accuracy {accuracy}% >= {min_acc}%, no regressions)")
    return 0


def cli() -> None:
    """Console-script entry point."""
    raise SystemExit(main())


if __name__ == "__main__":
    cli()
