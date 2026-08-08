"""Compare an evaluation run against a saved baseline."""

from __future__ import annotations

from typing import Any


def _case_index(results: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map case_id → result dict."""
    return {str(r.get("case_id")): r for r in results if r.get("case_id") is not None}


def compare_to_baseline(
    current: dict[str, Any],
    baseline: dict[str, Any],
    *,
    accuracy_drop_threshold: float = 0.0,
    summary_score_drop_threshold: float = 0.0,
) -> dict[str, Any]:
    """Detect regressions relative to a baseline report.

    Flags:
      - category accuracy drop (percentage points)
      - average summary score drop
      - cases that were category-correct in baseline but not now

    Args:
        current: Latest evaluation summary.
        baseline: Previously saved baseline summary.
        accuracy_drop_threshold: Minimum accuracy drop (pp) to flag (0 = any drop).
        summary_score_drop_threshold: Minimum avg summary drop to flag.

    Returns:
        Structured regression analysis dict.
    """
    cur_acc = float(current.get("category_accuracy_pct") or 0.0)
    base_acc = float(baseline.get("category_accuracy_pct") or 0.0)
    acc_delta = round(cur_acc - base_acc, 2)
    accuracy_regressed = acc_delta < -accuracy_drop_threshold

    cur_summary = current.get("average_summary_score")
    base_summary = baseline.get("average_summary_score")
    summary_delta: float | None = None
    summary_regressed = False
    if cur_summary is not None and base_summary is not None:
        summary_delta = round(float(cur_summary) - float(base_summary), 3)
        summary_regressed = summary_delta < -summary_score_drop_threshold

    base_by_id = _case_index(list(baseline.get("results") or []))
    cur_by_id = _case_index(list(current.get("results") or []))

    newly_failed: list[dict[str, Any]] = []
    for case_id, base_case in base_by_id.items():
        if not base_case.get("category_correct"):
            continue
        cur_case = cur_by_id.get(case_id)
        if cur_case is None:
            newly_failed.append(
                {
                    "case_id": case_id,
                    "reason": "missing_from_current_run",
                    "baseline_category": base_case.get("expected_category"),
                }
            )
            continue
        if not cur_case.get("category_correct"):
            newly_failed.append(
                {
                    "case_id": case_id,
                    "reason": "category_was_correct_now_wrong",
                    "expected_category": cur_case.get("expected_category"),
                    "predicted_category": cur_case.get("predicted_category"),
                    "baseline_predicted": base_case.get("predicted_category"),
                    "error": cur_case.get("error"),
                }
            )

    has_regression = bool(
        accuracy_regressed or summary_regressed or newly_failed
    )

    warnings: list[str] = []
    if accuracy_regressed:
        warnings.append(
            f"Category accuracy dropped: {base_acc}% → {cur_acc}% "
            f"(Δ {acc_delta} pp)"
        )
    if summary_regressed and summary_delta is not None:
        warnings.append(
            f"Average summary score dropped: {base_summary} → {cur_summary} "
            f"(Δ {summary_delta})"
        )
    if newly_failed:
        ids = ", ".join(item["case_id"] for item in newly_failed)
        warnings.append(
            f"{len(newly_failed)} case(s) regressed from correct → incorrect: {ids}"
        )

    return {
        "has_regression": has_regression,
        "baseline_prompt_version": baseline.get("prompt_version"),
        "baseline_timestamp": baseline.get("timestamp"),
        "baseline_model_name": baseline.get("model_name"),
        "category_accuracy": {
            "baseline": base_acc,
            "current": cur_acc,
            "delta_pp": acc_delta,
            "regressed": accuracy_regressed,
        },
        "average_summary_score": {
            "baseline": base_summary,
            "current": cur_summary,
            "delta": summary_delta,
            "regressed": summary_regressed,
        },
        "newly_failed_cases": newly_failed,
        "warnings": warnings,
    }
