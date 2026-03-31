"""Tests for the GitHub PR writer module."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch, MagicMock
import json

import pytest
import httpx

from autodoc.github.pr_writer import (
    create_documentation_pr,
    PrResult,
)
from autodoc.agent.judge import ScoredRewrite


def _make_scored_rewrite(**overrides) -> ScoredRewrite:
    rw = ScoredRewrite(
        file_path="docs/auth.md",
        section="Authentication",
        original="Old auth text",
        updated="New auth text",
        reason="Auth logic changed",
        confidence=0.9,
        reasoning="Good update",
    )
    rw.update(overrides)
    return rw


def _mock_response(status_code=200, json_data=None):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    resp.text = json.dumps(json_data or {})
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            "error", request=MagicMock(), response=resp
        )
    return resp


class TestCreateDocumentationPr:
    @pytest.mark.asyncio
    async def test_creates_pr_successfully(self):
        mock_client = AsyncMock()

        # Mock responses in order: get branch SHA, create branch, get file, update file, create PR
        mock_client.get.side_effect = [
            _mock_response(200, {"object": {"sha": "base123"}}),  # get default branch SHA
            _mock_response(200, {"content": "T2xkIGF1dGggdGV4dA==", "sha": "file123"}),  # get file (base64 of "Old auth text")
        ]
        mock_client.post.side_effect = [
            _mock_response(200, {}),  # create branch
            _mock_response(200, {"number": 42, "html_url": "https://github.com/o/r/pull/42"}),  # create PR
        ]
        mock_client.put.side_effect = [
            _mock_response(200, {}),  # update file
        ]

        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("autodoc.github.pr_writer.httpx.AsyncClient", return_value=mock_client):
            result = await create_documentation_pr(
                repo="owner/repo",
                rewrites=[_make_scored_rewrite()],
                token="ghp_test",
                head_sha="abc1234567",
                pr_title="docs: test",
                pr_body="Test body",
                auto_merge_threshold=0.95,  # High threshold so no auto-merge
            )

        assert result["pr_number"] == 42
        assert result["pr_url"] == "https://github.com/o/r/pull/42"
        assert result["auto_merged"] is False
        assert result["files_changed"] == 1

    @pytest.mark.asyncio
    async def test_auto_merges_when_confident(self):
        mock_client = AsyncMock()

        mock_client.get.side_effect = [
            _mock_response(200, {"object": {"sha": "base123"}}),
            _mock_response(200, {"content": "T2xkIGF1dGggdGV4dA==", "sha": "f1"}),
        ]
        mock_client.post.side_effect = [
            _mock_response(200, {}),  # create branch
            _mock_response(200, {"number": 10, "html_url": "https://github.com/o/r/pull/10"}),
        ]
        mock_client.put.side_effect = [
            _mock_response(200, {}),  # update file
            _mock_response(200, {}),  # merge PR
        ]

        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("autodoc.github.pr_writer.httpx.AsyncClient", return_value=mock_client):
            result = await create_documentation_pr(
                repo="owner/repo",
                rewrites=[_make_scored_rewrite(confidence=0.95)],
                token="ghp_test",
                head_sha="def7890",
                pr_title="docs: auto",
                pr_body="Auto body",
                auto_merge_threshold=0.85,  # Below confidence, so auto-merge
            )

        assert result["auto_merged"] is True

    @pytest.mark.asyncio
    async def test_skips_merge_when_below_threshold(self):
        mock_client = AsyncMock()

        mock_client.get.side_effect = [
            _mock_response(200, {"object": {"sha": "base123"}}),
            _mock_response(200, {"content": "T2xkIGF1dGggdGV4dA==", "sha": "f1"}),
        ]
        mock_client.post.side_effect = [
            _mock_response(200, {}),
            _mock_response(200, {"number": 5, "html_url": "https://github.com/o/r/pull/5"}),
        ]
        mock_client.put.side_effect = [
            _mock_response(200, {}),
        ]

        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("autodoc.github.pr_writer.httpx.AsyncClient", return_value=mock_client):
            result = await create_documentation_pr(
                repo="owner/repo",
                rewrites=[_make_scored_rewrite(confidence=0.5)],  # Low confidence
                token="ghp_test",
                head_sha="xyz",
                pr_title="docs: low",
                pr_body="Low body",
                auto_merge_threshold=0.85,
            )

        assert result["auto_merged"] is False
