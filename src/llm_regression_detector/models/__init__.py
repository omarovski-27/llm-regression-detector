"""Shared Pydantic schemas."""

from llm_regression_detector.models.schemas import (
    ClassificationOutput,
    EmailInput,
    FewShotExample,
    PromptConfig,
)

__all__ = [
    "ClassificationOutput",
    "EmailInput",
    "FewShotExample",
    "PromptConfig",
]
