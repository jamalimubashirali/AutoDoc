"""Tests for the agent graph compilation and routing."""

from __future__ import annotations

import pytest

from autodoc.agent.graph import build_graph, _should_update_docs, _should_writeback
from autodoc.agent.state import AgentState


class TestShouldUpdateDocs:
    """Tests for the classify conditional edge function."""

    def test_routes_to_extract_when_doc_impact_true(self):
        state: AgentState = {"doc_impact": True}
        assert _should_update_docs(state) == "extract_symbols"

    def test_routes_to_format_when_doc_impact_false(self):
        state: AgentState = {"doc_impact": False}
        assert _should_update_docs(state) == "format_output"

    def test_routes_to_format_on_error(self):
        state: AgentState = {"error": "something failed", "doc_impact": True}
        assert _should_update_docs(state) == "format_output"

    def test_defaults_to_extract_when_missing(self):
        state: AgentState = {}
        assert _should_update_docs(state) == "extract_symbols"


class TestShouldWriteback:
    """Tests for the writeback conditional edge function."""

    def test_routes_to_writeback_with_scored_rewrites(self):
        state: AgentState = {"scored_rewrites": [{"confidence": 0.9}]}
        assert _should_writeback(state) == "writeback"

    def test_routes_to_end_without_scored_rewrites(self):
        state: AgentState = {"scored_rewrites": []}
        assert _should_writeback(state) == "end"

    def test_routes_to_end_when_missing(self):
        state: AgentState = {}
        assert _should_writeback(state) == "end"


class TestBuildGraph:
    """Tests for graph compilation."""

    def test_graph_compiles(self):
        """Verify the graph compiles without errors."""
        graph = build_graph()
        assert graph is not None

    def test_graph_has_expected_nodes(self):
        """Verify all 8 nodes are registered."""
        graph = build_graph()
        node_names = set(graph.nodes.keys())
        expected = {
            "fetch_diff",
            "classify_changes",
            "extract_symbols",
            "retrieve_docs",
            "rewrite_docs",
            "judge_rewrites",
            "format_output",
            "writeback",
            "__start__",
        }
        assert expected.issubset(node_names), f"Missing nodes: {expected - node_names}"
