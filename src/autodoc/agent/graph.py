"""LangGraph agent graph — wires nodes into a compiled StateGraph.

The full Sprint 4 pipeline is:

    fetch_diff → classify ─┬─(impact)──→ extract → retrieve → rewrite → judge → format → writeback → END
                           └─(no impact)→ format → END

Conditional edges:
- After ``classify``: skip doc pipeline if no impact detected.
- After ``judge``: skip writeback if no rewrites scored above threshold.
"""

from __future__ import annotations

import logging

from langgraph.graph import END, StateGraph

from autodoc.agent.nodes import (
    classify_changes_node,
    extract_symbols_node,
    fetch_diff_node,
    format_output_node,
    judge_rewrites_node,
    retrieve_docs_node,
    rewrite_docs_node,
    writeback_node,
)
from autodoc.agent.state import AgentState
from autodoc.config import settings
from autodoc.webhook.models import GitHubPushEvent

logger = logging.getLogger(__name__)


def _should_update_docs(state: AgentState) -> str:
    """Conditional edge: route based on doc_impact classification."""
    if state.get("error"):
        return "format_output"
    if state.get("doc_impact", True):
        return "extract_symbols"
    return "format_output"


def _should_writeback(state: AgentState) -> str:
    """Conditional edge: skip writeback if no scored rewrites."""
    scored = state.get("scored_rewrites", [])
    if not scored:
        return "end"
    return "writeback"


def build_graph() -> StateGraph:
    """Build and compile the agent StateGraph.

    Returns a compiled graph that can be invoked with an initial state.
    """
    graph = StateGraph(AgentState)

    # ── Add nodes ───────────────────────────────────────
    graph.add_node("fetch_diff", fetch_diff_node)
    graph.add_node("classify_changes", classify_changes_node)
    graph.add_node("extract_symbols", extract_symbols_node)
    graph.add_node("retrieve_docs", retrieve_docs_node)
    graph.add_node("rewrite_docs", rewrite_docs_node)
    graph.add_node("judge_rewrites", judge_rewrites_node)
    graph.add_node("format_output", format_output_node)
    graph.add_node("writeback", writeback_node)

    # ── Edges ───────────────────────────────────────────
    graph.set_entry_point("fetch_diff")

    graph.add_edge("fetch_diff", "classify_changes")

    # Conditional: skip to format_output if no doc impact
    graph.add_conditional_edges(
        "classify_changes",
        _should_update_docs,
        {
            "extract_symbols": "extract_symbols",
            "format_output": "format_output",
        },
    )

    graph.add_edge("extract_symbols", "retrieve_docs")
    graph.add_edge("retrieve_docs", "rewrite_docs")
    graph.add_edge("rewrite_docs", "judge_rewrites")
    graph.add_edge("judge_rewrites", "format_output")

    # After format_output, conditionally write back
    graph.add_conditional_edges(
        "format_output",
        _should_writeback,
        {
            "writeback": "writeback",
            "end": END,
        },
    )

    graph.add_edge("writeback", END)

    return graph.compile()


# ── Singleton compiled graph ────────────────────────────
_compiled_graph = None


def get_graph():
    """Return a singleton compiled graph."""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_graph()
        logger.info("Agent graph compiled")
    return _compiled_graph


# ── Convenience entry point ─────────────────────────────
async def run_agent(
    event: GitHubPushEvent, 
    repo_path: str = "",
    is_bootstrapping: bool = False
) -> AgentState:
    """Run the full agent pipeline for a push event.

    Parameters
    ----------
    event : GitHubPushEvent
        The parsed webhook push event.
    repo_path : str
        Local file path to repo root.
    is_bootstrapping : bool
        If True, the agent should proactively generate missing docs.

    Returns
    -------
    AgentState
        The final state after all nodes have executed.
    """
    graph = get_graph()

    initial_state: AgentState = {
        "repo": event.repository.full_name,
        "base_sha": event.before,
        "head_sha": event.after,
        "branch": event.branch,
        "commit_messages": [c.message for c in event.commits],
        "changed_files": event.all_changed_files,
        "github_token": settings.github_token,
        "repo_path": repo_path,
        "is_bootstrapping": is_bootstrapping,
    }

    logger.info(
        "Running agent for %s @ %s (%d files changed)",
        initial_state["repo"],
        initial_state["head_sha"][:7],
        len(initial_state["changed_files"]),
    )

    result = await graph.ainvoke(initial_state)

    logger.info(
        "Agent complete — type=%s  rewrites=%d  confidence=%.3f  pr=%s",
        result.get("change_type", "?"),
        len(result.get("rewrites", [])),
        result.get("avg_confidence", 0.0),
        result.get("pr_result", {}).get("pr_url", "(none)"),
    )

    return result
