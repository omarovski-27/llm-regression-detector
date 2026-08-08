"""Pydantic models for the email classification feature and prompt config."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


Category = Literal["billing", "technical", "account", "general"]


class EmailInput(BaseModel):
    """Raw customer support email to be classified."""

    text: str = Field(..., min_length=1, description="Raw email body text")


class ClassificationOutput(BaseModel):
    """Structured classification result for a support email."""

    category: Category = Field(
        ...,
        description="Primary support category for the email",
    )
    summary: str = Field(
        ...,
        min_length=1,
        description="Short plain-language summary of the customer's request",
    )


class FewShotExample(BaseModel):
    """A single few-shot example used in the prompt."""

    email: str = Field(..., description="Example input email text")
    category: Category
    summary: str


class PromptConfig(BaseModel):
    """Versioned prompt and model settings for the classifier.

    Loaded from prompts/*.yaml via ``eval.runner.load_prompt_config``.
    """

    version: str = Field(..., description="Prompt version identifier, e.g. 'v1'")
    system_prompt: str = Field(..., min_length=1, description="System instructions")
    few_shot_examples: list[FewShotExample] = Field(
        default_factory=list,
        description="Optional few-shot examples included in the prompt",
    )
    model_name: str = Field(
        default="gpt-4o-mini",
        description="OpenAI model name",
    )
    temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=2.0,
        description="Sampling temperature (0.0 recommended for eval stability)",
    )
