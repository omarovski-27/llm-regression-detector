"""LLM-powered customer support email classifier.

Evaluated against data/golden/ via ``eval.runner.run_evaluation``.
"""

from __future__ import annotations

import json
import logging
from typing import Final

from openai import APIError, OpenAI, OpenAIError

from llm_regression_detector.models.schemas import (
    ClassificationOutput,
    PromptConfig,
)

logger = logging.getLogger(__name__)

_USER_MESSAGE_TEMPLATE: Final[str] = """Classify the following customer support email.

Email:
---
{email}
---

Respond with the category and a short summary."""


class ClassificationError(Exception):
    """Raised when email classification fails."""


def _build_messages(email: str, prompt_config: PromptConfig) -> list[dict[str, str]]:
    """Assemble chat messages from prompt config and the target email."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": prompt_config.system_prompt},
    ]

    for example in prompt_config.few_shot_examples:
        messages.append(
            {
                "role": "user",
                "content": _USER_MESSAGE_TEMPLATE.format(email=example.email),
            }
        )
        messages.append(
            {
                "role": "assistant",
                "content": json.dumps(
                    {"category": example.category, "summary": example.summary}
                ),
            }
        )

    messages.append(
        {
            "role": "user",
            "content": _USER_MESSAGE_TEMPLATE.format(email=email),
        }
    )
    return messages


def classify_email(
    email: str,
    prompt_config: PromptConfig,
    *,
    client: OpenAI | None = None,
) -> ClassificationOutput:
    """Classify a support email using the OpenAI API.

    Args:
        email: Raw email body text.
        prompt_config: Versioned prompt + model settings.
        client: Optional OpenAI client (injected for tests). Defaults to a
            new client that reads OPENAI_API_KEY from the environment.

    Returns:
        Structured classification with category and summary.

    Raises:
        ValueError: If the email text is empty.
        ClassificationError: If the API call or response parsing fails.
    """
    text = email.strip()
    if not text:
        raise ValueError("email must be a non-empty string")

    openai_client = client or OpenAI()
    messages = _build_messages(text, prompt_config)

    try:
        # Use structured outputs via response_format when available.
        completion = openai_client.beta.chat.completions.parse(
            model=prompt_config.model_name,
            messages=messages,
            temperature=prompt_config.temperature,
            response_format=ClassificationOutput,
        )
    except (APIError, OpenAIError) as exc:
        logger.exception("OpenAI API error during classification")
        raise ClassificationError(f"OpenAI API request failed: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 — surface unexpected SDK issues cleanly
        logger.exception("Unexpected error during classification")
        raise ClassificationError(f"Classification failed: {exc}") from exc

    message = completion.choices[0].message
    if message.refusal:
        raise ClassificationError(f"Model refused to classify: {message.refusal}")

    parsed = message.parsed
    if parsed is None:
        raise ClassificationError("Model returned no parseable classification output")

    return parsed
