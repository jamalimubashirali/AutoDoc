"""Tests for the LLM-as-a-judge module."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from autodoc.agent.judge import evaluate_rewrites, score_rewrite, ScoredRewrite
from autodoc.agent.state import DocRewrite


def _make_rewrite(**overrides) -> DocRewrite:
    rw = DocRewrite(
        file_path="docs/auth.md",
        section="Authentication",
        original="Old text",
        updated="New text",
        reason="Auth changed",
    )
    rw.update(overrides)
    return rw


def _make_context() -> dict:
    return {
        "change_type": "bugfix",
        "change_summary": "Fixed auth logic",
        "repo": "owner/repo",
    }


class TestScoreRewrite:
    @pytest.mark.asyncio
    async def test_scores_with_llm(self):
        llm_response = json.dumps({
            "accuracy": 0.9,
            "relevance": 0.85,
            "completeness": 0.8,
            "consistency": 0.95,
            "overall": 0.88,
            "reasoning": "Well-written update",
        })

        with patch("autodoc.agent.judge.chat_completion", new_callable=AsyncMock, return_value=llm_response):
            result = await score_rewrite(_make_rewrite(), _make_context())

        assert result["confidence"] == 0.88
        assert result["reasoning"] == "Well-written update"
        assert result["file_path"] == "docs/auth.md"

    @pytest.mark.asyncio
    async def test_clamps_to_valid_range(self):
        llm_response = json.dumps({
            "overall": 1.5,  # Out of range
            "reasoning": "test",
        })

        with patch("autodoc.agent.judge.chat_completion", new_callable=AsyncMock, return_value=llm_response):
            result = await score_rewrite(_make_rewrite(), _make_context())

        assert result["confidence"] == 1.0  # Clamped

    @pytest.mark.asyncio
    async def test_handles_llm_failure(self):
        with patch("autodoc.agent.judge.chat_completion", new_callable=AsyncMock, side_effect=Exception("fail")):
            result = await score_rewrite(_make_rewrite(), _make_context())

        assert result["confidence"] == 0.5  # Default
        assert "fail" in result["reasoning"]


class TestEvaluateRewrites:
    @pytest.mark.asyncio
    async def test_evaluates_multiple_rewrites(self):
        llm_response = json.dumps({"overall": 0.85, "reasoning": "good"})

        with patch("autodoc.agent.judge.chat_completion", new_callable=AsyncMock, return_value=llm_response):
            results = await evaluate_rewrites(
                [_make_rewrite(), _make_rewrite(file_path="docs/api.md")],
                _make_context(),
            )

        assert len(results) == 2
        assert all(r["confidence"] == 0.85 for r in results)

    @pytest.mark.asyncio
    async def test_empty_rewrites(self):
        results = await evaluate_rewrites([], _make_context())
        assert results == []
