"""Agent state schema — the single TypedDict that flows through the graph.

Every node reads from and writes to this state.  LangGraph manages
merging partial updates returned by each node into the accumulating
state dictionary.
"""

from __future__ import annotations

from typing import TypedDict

from autodoc.parser.diff_parser import DiffFile
from autodoc.parser.symbol_extractor import Symbol
from autodoc.rag.chunker import DocChunk


class DocRewrite(TypedDict):
    """A proposed documentation update."""

    file_path: str
    section: str
    original: str
    updated: str
    reason: str


class AgentState(TypedDict, total=False):
    """Full state that flows through the LangGraph pipeline.

    Each node reads fields it needs and returns a partial dict with
    updates.  LangGraph handles the merge.
    """

    # ── Input (set by run_agent) ────────────────────────
    repo: str                          # "owner/repo"
    base_sha: str                      # Before SHA
    head_sha: str                      # After SHA
    branch: str                        # Branch name
    commit_messages: list[str]         # Commit messages in the push
    changed_files: list[str]           # All changed file paths
    github_token: str                  # PAT for API calls
    repo_path: str                     # Local file path to repo root (Sprint 6)
    is_bootstrapping: bool             # Flag for proactive docs generation (Sprint 6)

    # ── Diff fetch ──────────────────────────────────────
    diff_files: list[DiffFile]         # Parsed diff objects
    source_files: list[DiffFile]       # Filtered: code files only
    doc_files: list[DiffFile]          # Filtered: doc files only

    # ── Symbol extraction ───────────────────────────────
    symbols: list[Symbol]              # All extracted symbols
    affected_symbols: list[Symbol]     # Symbols in changed lines

    # ── Classification ──────────────────────────────────
    change_summary: str                # LLM-generated classification
    change_type: str                   # "feature" | "bugfix" | "refactor" | "docs" | "config"
    doc_impact: bool                   # Whether docs need updating

    # ── RAG retrieval ───────────────────────────────────
    retrieved_docs: list[DocChunk]     # Relevant doc chunks

    # ── Doc rewriting ───────────────────────────────────
    rewrites: list[DocRewrite]         # Proposed doc updates

    # ── Judge (Sprint 4) ────────────────────────────────
    scored_rewrites: list[dict]        # Rewrites with confidence scores
    confidence_scores: list[float]     # Individual scores
    avg_confidence: float              # Average confidence

    # ── Write-back (Sprint 4) ───────────────────────────
    pr_result: dict                    # PrResult from GitHub writer
    auto_merged: bool                  # Whether PR was auto-merged

    # ── Output ──────────────────────────────────────────
    pr_title: str                      # Suggested PR title
    pr_body: str                       # Suggested PR body (markdown)

    # ── Error handling ──────────────────────────────────
    error: str | None                  # Set if a node fails
