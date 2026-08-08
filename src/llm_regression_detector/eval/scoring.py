"""Summary quality scoring (LLM-as-judge).

Rates predicted summaries against expected golden summaries on a 1–5 scale.
"""

from __future__ import annotations

import logging
from typing import Final

from openai import OpenAI
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

DEFAULT_JUDGE_MODEL: Final[str] = "gpt-4o-mini"

_JUDGE_SYSTEM_PROMPT: Final[str] = """\
You are an expert evaluator for customer-support email summaries.

Compare the PREDICTED summary to the EXPECTED (reference) summary.
Score factual quality on a 1–5 scale:

5 — Excellent: captures all key facts; same intent; minor wording differences OK
4 — Good: captures main points; misses at most one minor detail
3 — Acceptable: roughly correct topic; missing or slightly wrong secondary details
2 — Poor: incomplete or partially wrong; significant gaps
1 — Bad: wrong intent, invents facts, or nearly useless

Be strict about factual errors and invented details.
Ignore pure style differences (tone, length within reason, synonym choice).
"""


class SummaryJudgment(BaseModel):
    """Structured LLM-as-judge output for summary quality."""

    score: int = Field(..., ge=1, le=5, description="Quality score from 1 (bad) to 5 (excellent)")
    rationale: str = Field(
        default="",
        description="Brief reason for the score",
    )


def score_summary(
    expected_summary: str,
    predicted_summary: str,
    *,
    client: OpenAI | None = None,
    model: str = DEFAULT_JUDGE_MODEL,
) -> SummaryJudgment:
    """Rate how well ``predicted_summary`` matches ``expected_summary``.

    Args:
        expected_summary: Golden reference summary.
        predicted_summary: Model-generated summary.
        client: Optional OpenAI client (injected for tests).
        model: Judge model name (default gpt-4o-mini).

    Returns:
        SummaryJudgment with score 1–5 and a short rationale.

    Raises:
        Exception: Propagates API / parse errors to the caller.
    """
    openai_client = client or OpenAI()
    user_content = (
        f"EXPECTED summary:\n{expected_summary.strip()}\n\n"
        f"PREDICTED summary:\n{predicted_summary.strip()}\n\n"
        "Return a score from 1 to 5 and a brief rationale."
    )

    completion = openai_client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": _JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=0.0,
        response_format=SummaryJudgment,
    )

    message = completion.choices[0].message
    if message.refusal:
        raise RuntimeError(f"Judge model refused: {message.refusal}")
    if message.parsed is None:
        raise RuntimeError("Judge model returned no parseable judgment")

    return message.parsed
