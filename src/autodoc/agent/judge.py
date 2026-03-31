"""LLM-as-a-judge — evaluates documentation rewrite quality.

Each rewrite is scored on accuracy, relevance, completeness, and
consistency.  Returns a 0.0–1.0 confidence score.
"""

from __future__ import annotations

import json
import logging
from typing import Any, TypedDict

from autodoc.agent.state import DocRewrite
from autodoc.llm.client import chat_completion

logger = logging.getLogger(__name__)


class ScoredRewrite(TypedDict):
    """A DocRewrite enriched with a confidence score."""

    file_path: str
    section: str
    original: str
    updated: str
    reason: str
    confidence: float
    reasoning: str


async def score_rewrite(
    rewrite: DocRewrite,
    context: dict[str, Any],
) -> ScoredRewrite:
    """Score a single documentation rewrite using the LLM.

    Parameters
    ----------
    rewrite : DocRewrite
        The proposed documentation update.
    context : dict
        Additional context (change_summary, change_type, etc.)

    Returns
    -------
    ScoredRewrite
        The rewrite with ``confidence`` (0.0–1.0) and ``reasoning``.
    """
    messages = [
        {
            "role": "system",
            "content": (
                "You are a documentation quality judge. Evaluate a proposed "
                "documentation update and score it on a 0.0 to 1.0 scale.\n\n"
                "Evaluate on these 4 criteria:\n"
                "1. **Accuracy**: Is the update factually correct?\n"
                "2. **Relevance**: Does it address the actual code change?\n"
                "3. **Completeness**: Does it cover all necessary information?\n"
                "4. **Consistency**: Is the style consistent with existing docs?\n\n"
                "Respond with a JSON object:\n"
                '- "accuracy": 0.0-1.0\n'
                '- "relevance": 0.0-1.0\n'
                '- "completeness": 0.0-1.0\n'
                '- "consistency": 0.0-1.0\n'
                '- "overall": 0.0-1.0 (weighted average)\n'
                '- "reasoning": brief explanation\n'
                "Respond with ONLY the JSON object, no markdown fences."
            ),
        },
        {
            "role": "user",
            "content": (
                f"## Code Change Context\n"
                f"**Type:** {context.get('change_type', 'unknown')}\n"
                f"**Summary:** {context.get('change_summary', '')}\n\n"
                f"## Proposed Documentation Update\n"
                f"**File:** {rewrite['file_path']}\n"
                f"**Section:** {rewrite['section']}\n"
                f"**Reason:** {rewrite['reason']}\n\n"
                f"**Original text:**\n```\n{rewrite['original'] or '(new section)'}\n```\n\n"
                f"**Updated text:**\n```\n{rewrite['updated']}\n```"
            ),
        },
    ]

    try:
        response = await chat_completion(
            messages,
            temperature=0.1,
            max_tokens=256,
            response_format={"type": "json_object"},
        )
        result = json.loads(response)
        confidence = float(result.get("overall", 0.5))
        reasoning = result.get("reasoning", "")
    except Exception as exc:
        logger.warning("Judge scoring failed for %s: %s", rewrite["file_path"], exc)
        confidence = 0.5  # Neutral default
        reasoning = f"Scoring failed: {exc}"

    # Clamp to [0.0, 1.0]
    confidence = max(0.0, min(1.0, confidence))

    return ScoredRewrite(
        file_path=rewrite["file_path"],
        section=rewrite["section"],
        original=rewrite["original"],
        updated=rewrite["updated"],
        reason=rewrite["reason"],
        confidence=confidence,
        reasoning=reasoning,
    )


async def evaluate_rewrites(
    rewrites: list[DocRewrite],
    context: dict[str, Any],
) -> list[ScoredRewrite]:
    """Score all rewrites and return them with confidence scores.

    Parameters
    ----------
    rewrites : list[DocRewrite]
        The proposed documentation updates.
    context : dict
        Change context for the judge.

    Returns
    -------
    list[ScoredRewrite]
        Rewrites with confidence scores attached.
    """
    if not rewrites:
        return []

    scored: list[ScoredRewrite] = []
    for rewrite in rewrites:
        result = await score_rewrite(rewrite, context)
        scored.append(result)
        logger.info(
            "Judge: %s — %.2f (%s)",
            result["file_path"],
            result["confidence"],
            result["reasoning"][:60],
        )

    avg_score = sum(s["confidence"] for s in scored) / len(scored) if scored else 0.0
    logger.info(
        "Judge complete: %d rewrites, avg confidence %.3f",
        len(scored),
        avg_score,
    )

    return scored
