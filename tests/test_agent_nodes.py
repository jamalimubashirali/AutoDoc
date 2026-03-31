"""Tests for agent nodes — each node tested in isolation with mocks."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch, MagicMock
import json

import pytest

from autodoc.agent.nodes import (
    classify_changes_node,
    extract_symbols_node,
    fetch_diff_node,
    format_output_node,
    retrieve_docs_node,
    rewrite_docs_node,
)
from autodoc.agent.state import AgentState
from autodoc.parser.diff_parser import DiffFile, DiffHunk
from autodoc.parser.symbol_extractor import Symbol
from autodoc.rag.chunker import DocChunk


# ── Helpers ─────────────────────────────────────────────
def _make_diff_file(
    path: str = "src/auth.py",
    status: str = "modified",
    added_lines: list[str] | None = None,
) -> DiffFile:
    hunk = DiffHunk(
        old_start=10, old_count=3, new_start=10, new_count=5,
        lines=[
            " class AuthService:",
            "-    old_method()",
            "+    def login(self, user, pwd):",
            "+        return self._auth(user, pwd)",
            "+    def _auth(self, u, p):",
            "+        pass",
        ],
    )
    return DiffFile(path=path, status=status, hunks=[hunk])


def _base_state(**overrides) -> AgentState:
    """Create a minimal valid state for testing."""
    state: AgentState = {
        "repo": "testowner/testrepo",
        "base_sha": "abc1234",
        "head_sha": "def5678",
        "branch": "main",
        "commit_messages": ["fix: update auth logic"],
        "changed_files": ["src/auth.py"],
        "github_token": "ghp_test",
    }
    state.update(overrides)
    return state


# ── Tests ───────────────────────────────────────────────
class TestFetchDiffNode:
    """Tests for fetch_diff_node."""

    @pytest.mark.asyncio
    async def test_fetches_and_partitions_files(self):
        mock_files = [
            _make_diff_file("src/auth.py"),
            _make_diff_file("README.md"),
        ]

        with patch("autodoc.agent.nodes.fetch_diff", new_callable=AsyncMock, return_value=mock_files):
            result = await fetch_diff_node(_base_state())

        assert "diff_files" in result
        assert len(result["diff_files"]) == 2
        assert len(result["source_files"]) == 1
        assert len(result["doc_files"]) == 1

    @pytest.mark.asyncio
    async def test_handles_fetch_error(self):
        with patch("autodoc.agent.nodes.fetch_diff", new_callable=AsyncMock, side_effect=Exception("API error")):
            result = await fetch_diff_node(_base_state())

        assert result["error"] is not None
        assert "Diff fetch failed" in result["error"]


class TestClassifyChangesNode:
    """Tests for classify_changes_node."""

    @pytest.mark.asyncio
    async def test_classifies_with_llm(self):
        llm_response = json.dumps({
            "change_type": "bugfix",
            "change_summary": "Fixed auth logic",
            "doc_impact": True,
        })

        state = _base_state(diff_files=[_make_diff_file()])

        with patch("autodoc.agent.nodes.chat_completion", new_callable=AsyncMock, return_value=llm_response):
            result = await classify_changes_node(state)

        assert result["change_type"] == "bugfix"
        assert result["doc_impact"] is True
        assert "Fixed auth" in result["change_summary"]

    @pytest.mark.asyncio
    async def test_empty_diff_returns_no_impact(self):
        state = _base_state(diff_files=[])
        result = await classify_changes_node(state)

        assert result["doc_impact"] is False
        assert result["change_type"] == "none"

    @pytest.mark.asyncio
    async def test_handles_llm_failure(self):
        state = _base_state(diff_files=[_make_diff_file()])

        with patch("autodoc.agent.nodes.chat_completion", new_callable=AsyncMock, side_effect=Exception("LLM error")):
            result = await classify_changes_node(state)

        # Should default to doc_impact=True on failure
        assert result["doc_impact"] is True
        assert result["change_type"] == "unknown"


class TestExtractSymbolsNode:
    """Tests for extract_symbols_node."""

    @pytest.mark.asyncio
    async def test_extracts_from_python_files(self):
        state = _base_state(source_files=[_make_diff_file("src/auth.py")])
        result = await extract_symbols_node(state)

        assert "symbols" in result
        assert "affected_symbols" in result

    @pytest.mark.asyncio
    async def test_skips_non_python_files(self):
        state = _base_state(source_files=[_make_diff_file("src/app.js")])
        result = await extract_symbols_node(state)

        assert result["symbols"] == []


class TestRetrieveDocsNode:
    """Tests for retrieve_docs_node."""

    @pytest.mark.asyncio
    async def test_retrieves_docs(self):
        mock_chunks = [
            DocChunk(content="Auth docs", metadata={"file_path": "docs/auth.md"}),
        ]

        state = _base_state(
            affected_symbols=[],
            changed_files=["src/auth.py"],
            change_type="bugfix",
            commit_messages=["fix: auth"],
        )

        with patch("autodoc.agent.nodes.retrieve_relevant_docs", new_callable=AsyncMock, return_value=mock_chunks), \
             patch("autodoc.agent.nodes.VectorStore"):
            result = await retrieve_docs_node(state)

        assert len(result["retrieved_docs"]) == 1


class TestRewriteDocsNode:
    """Tests for rewrite_docs_node."""

    @pytest.mark.asyncio
    async def test_generates_rewrites(self):
        llm_response = json.dumps({
            "rewrites": [
                {
                    "file_path": "docs/auth.md",
                    "section": "Authentication",
                    "original": "Old auth text",
                    "updated": "New auth text",
                    "reason": "Auth logic changed",
                }
            ]
        })

        state = _base_state(
            change_summary="Fixed auth",
            affected_symbols=[
                Symbol(name="login", type="method", line_start=10, line_end=15,
                       file_path="src/auth.py", docstring="Login method")
            ],
            retrieved_docs=[
                DocChunk(content="Auth section", metadata={"file_path": "docs/auth.md", "chunk_index": 0})
            ],
        )

        with patch("autodoc.agent.nodes.chat_completion", new_callable=AsyncMock, return_value=llm_response):
            result = await rewrite_docs_node(state)

        assert len(result["rewrites"]) == 1
        assert result["rewrites"][0]["file_path"] == "docs/auth.md"

    @pytest.mark.asyncio
    async def test_no_context_returns_empty(self):
        state = _base_state(
            change_summary="",
            affected_symbols=[],
            retrieved_docs=[],
        )
        result = await rewrite_docs_node(state)
        assert result["rewrites"] == []


class TestFormatOutputNode:
    """Tests for format_output_node."""

    @pytest.mark.asyncio
    async def test_formats_pr_with_rewrites(self):
        state = _base_state(
            change_summary="Fixed auth logic",
            change_type="bugfix",
            rewrites=[
                {
                    "file_path": "docs/auth.md",
                    "section": "Authentication",
                    "original": "Old text",
                    "updated": "New text",
                    "reason": "Auth changed",
                }
            ],
        )

        result = await format_output_node(state)

        assert "bugfix" in result["pr_title"]
        assert "docs/auth.md" in result["pr_body"]
        assert "AutoDoc" in result["pr_body"]

    @pytest.mark.asyncio
    async def test_no_rewrites_returns_empty_title(self):
        state = _base_state(rewrites=[])
        result = await format_output_node(state)

        assert result["pr_title"] == ""
        assert "No documentation updates" in result["pr_body"]
