"""Evaluation engine for golden-dataset regression detection.

Import from submodules, e.g.::

    from llm_regression_detector.eval.runner import run_evaluation

TODO (Phase 3): CI integration and alerting.
"""

__all__ = [
    "compare_to_baseline",
    "evaluate_single_case",
    "load_golden_dataset",
    "load_prompt_config",
    "run_evaluation",
    "save_baseline",
    "score_summary",
]


def __getattr__(name: str):
    """Lazy exports so ``python -m ...eval.runner`` does not double-import."""
    if name in {
        "evaluate_single_case",
        "load_golden_dataset",
        "load_prompt_config",
        "run_evaluation",
    }:
        from llm_regression_detector.eval import runner

        return getattr(runner, name)
    if name == "score_summary":
        from llm_regression_detector.eval.scoring import score_summary

        return score_summary
    if name == "compare_to_baseline":
        from llm_regression_detector.eval.regression import compare_to_baseline

        return compare_to_baseline
    if name == "save_baseline":
        from llm_regression_detector.eval.reporting import save_baseline

        return save_baseline
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
