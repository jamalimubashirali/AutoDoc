"""LangGraph agent nodes — each function is a graph node.

Every node has the signature ``(state: AgentState) -> dict`` and returns
a partial state update.  Nodes are pure functions that compose Sprint 2
modules (LLM, parser, RAG) into the agent pipeline.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from autodoc.agent.state import AgentState, DocRewrite
from autodoc.config import settings
from autodoc.llm.client import chat_completion
from autodoc.parser.diff_parser import DiffFile, fetch_diff
from autodoc.parser.symbol_extractor import (
    extract_python_symbols,
    find_affected_symbols,
    Symbol,
)
from autodoc.parser.generic_parser import extract_generic_symbols
from autodoc.rag.retriever import build_retrieval_query, retrieve_relevant_docs
from autodoc.rag.store import VectorStore

logger = logging.getLogger(__name__)


# ── 1. Fetch Diff ──────────────────────────────────────
async def fetch_diff_node(state: AgentState) -> dict:
    """Fetch the diff between base and head commits via GitHub Compare API.

    Partitions results into source files and documentation files.
    """
    try:
        diff_files = await fetch_diff(
            repo=state["repo"],
            base=state["base_sha"],
            head=state["head_sha"],
            token=state["github_token"],
        )
    except Exception as exc:
        logger.error("Failed to fetch diff: %s", exc)
        return {"error": f"Diff fetch failed: {exc}", "diff_files": []}

    source_files = [f for f in diff_files if f.is_source_code]
    doc_files = [f for f in diff_files if f.is_documentation]

    logger.info(
        "Diff fetched — %d files (%d source, %d docs)",
        len(diff_files),
        len(source_files),
        len(doc_files),
    )

    return {
        "diff_files": diff_files,
        "source_files": source_files,
        "doc_files": doc_files,
    }


# ── 2. Classify Changes ────────────────────────────────
async def classify_changes_node(state: AgentState) -> dict:
    """Use the LLM to classify what type of change this push represents.

    Determines the change type and whether documentation should be updated.
    """
    diff_files: list[DiffFile] = state.get("diff_files", [])

    if not diff_files:
        return {
            "change_summary": "No files changed.",
            "change_type": "none",
            "doc_impact": False,
        }

    # Build a concise summary of changed files for the LLM
    file_summary = "\n".join(
        f"- {f.path} ({f.status}, {len(f.hunks)} hunks, "
        f"+{sum(len(h.added_lines) for h in f.hunks)}/-{sum(len(h.removed_lines) for h in f.hunks)} lines)"
        for f in diff_files[:30]  # Cap to avoid token overload
    )

    commit_msgs = "\n".join(
        f"- {msg}" for msg in state.get("commit_messages", [])[:10]
    )

    messages = [
        {
            "role": "system",
            "content": (
                "You are a code change classifier. Analyze the changes and respond "
                "with a JSON object containing:\n"
                '- "change_type": one of "feature", "bugfix", "refactor", "docs", "config", "test"\n'
                '- "change_summary": a 1-2 sentence summary of what changed\n'
                '- "doc_impact": boolean, true if documentation should be updated\n'
                "Respond with ONLY the JSON object, no markdown fences."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Repository: {state.get('repo', 'unknown')}\n"
                f"Branch: {state.get('branch', 'unknown')}\n\n"
                f"Commit messages:\n{commit_msgs}\n\n"
                f"Changed files:\n{file_summary}"
            ),
        },
    ]

    # ── 3. Force impact if bootstrapping (Sprint 6) ─────
    is_bootstrapping = state.get("is_bootstrapping", False)
    if is_bootstrapping:
        logger.info("Forcing doc_impact=True for bootstrapping")
        return {
            "change_summary": "Initial project documentation bootstrapping.",
            "change_type": "setup",
            "doc_impact": True,
        }

    try:
        response = await chat_completion(
            messages,
            temperature=0.1,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )
        result = json.loads(response)
        change_type = result.get("change_type", "unknown")
        change_summary = result.get("change_summary", "")
        doc_impact = result.get("doc_impact", True)
    except Exception as exc:
        logger.warning("Classification failed, defaulting to doc_impact=True: %s", exc)
        change_type = "unknown"
        change_summary = f"Classification failed: {exc}"
        doc_impact = True  # Default to updating docs as a safety measure

    logger.info(
        "Classified: type=%s  doc_impact=%s  summary=%.80s",
        change_type,
        doc_impact,
        change_summary,
    )

    return {
        "change_type": change_type,
        "change_summary": change_summary,
        "doc_impact": doc_impact,
    }


# ── 3. Extract Symbols ─────────────────────────────────
async def extract_symbols_node(state: AgentState) -> dict:
    """Extract AST symbols from changed Python source files.

    Maps changed diff lines to affected function/class definitions.
    """
    source_files: list[DiffFile] = state.get("source_files", [])
    all_symbols: list[Symbol] = []
    affected: list[Symbol] = []

    for diff_file in source_files:
        if not diff_file.path.endswith(".py"):
            continue

        # Reconstruct or read the source for AST parsing (Sprint 6)
        repo_path = state.get("repo_path")
        file_content = ""
        
        if repo_path:
            full_path = Path(repo_path) / diff_file.path
            if full_path.exists():
                file_content = full_path.read_text(errors="ignore")
        
        if not file_content:
            # Fallback: extract symbols from the diff hunks' added lines
            # Note: This is less accurate for finding parent classes/scopes
            file_content = "\n".join(
                line for hunk in diff_file.hunks for line in hunk.added_lines
            )

        if not file_content.strip():
            continue

        # Choose extractor (Sprint 6)
        if diff_file.path.endswith(".py"):
            symbols = extract_python_symbols(file_content, diff_file.path)
        else:
            symbols = extract_generic_symbols(file_content, diff_file.path)
            
        all_symbols.extend(symbols)

        # Find symbols affected by changed lines
        changed_lines: set[int] = set()
        for hunk in diff_file.hunks:
            changed_lines.update(
                range(hunk.new_start, hunk.new_start + hunk.new_count)
            )

        file_affected = find_affected_symbols(symbols, changed_lines)
        affected.extend(file_affected)

    logger.info(
        "Extracted %d symbols, %d affected by changes",
        len(all_symbols),
        len(affected),
    )

    return {
        "symbols": all_symbols,
        "affected_symbols": affected,
    }


# ── 4. Retrieve Docs ───────────────────────────────────
async def retrieve_docs_node(state: AgentState) -> dict:
    """Retrieve relevant documentation using RAG.

    Builds a query from the change context and finds the most
    relevant existing doc chunks from the vector store.
    """
    affected_symbols = state.get("affected_symbols", [])
    changed_files = state.get("changed_files", [])
    change_type = state.get("change_type", "")
    commit_msgs = state.get("commit_messages", [])

    # Build retrieval query from context
    query = build_retrieval_query(
        changed_symbols=[s.qualified_name for s in affected_symbols],
        changed_files=changed_files,
        change_type=change_type,
        commit_message=" | ".join(commit_msgs[:5]),
    )

    if not query.strip():
        logger.info("No query context — skipping retrieval")
        return {"retrieved_docs": []}

    try:
        store = VectorStore()
        docs = await retrieve_relevant_docs(query, store, top_k=5)
    except Exception as exc:
        logger.warning("RAG retrieval failed: %s", exc)
        docs = []

    logger.info("Retrieved %d relevant doc chunks", len(docs))
    return {"retrieved_docs": docs}


# ── 5. Rewrite Docs ────────────────────────────────────
async def rewrite_docs_node(state: AgentState) -> dict:
    """Use the LLM to propose documentation updates.

    Takes the change context and retrieved doc chunks, then
    generates specific doc rewrites.
    """
    change_summary = state.get("change_summary", "")
    affected_symbols = state.get("affected_symbols", [])
    retrieved_docs = state.get("retrieved_docs", [])

    if not retrieved_docs and not affected_symbols:
        logger.info("No context for doc rewriting — skipping")
        return {"rewrites": []}

    # Build context for the LLM
    symbol_desc = "\n".join(
        f"- {s.qualified_name} ({s.type}): {s.docstring[:100]}"
        for s in affected_symbols[:10]
    )

    doc_context = "\n\n---\n\n".join(
        f"**{d.file_path}** (chunk {d.chunk_index}):\n{d.content[:500]}"
        for d in retrieved_docs[:5]
    )

    is_bootstrapping = state.get("is_bootstrapping", False)
    if is_bootstrapping:
        system_prompt = (
            "You are a technical documentation architect. This is a NEW project "
            "with zero existing documentation. Your task is to generate a "
            "comprehensive documentation suite from scratch.\n\n"
            "Respond with a JSON object containing a \"rewrites\" array. Focus on creating:\n"
            "1. A high-quality README.md (project overview, installation, usage, architecture).\n"
            "2. Initial API references for discovered symbols.\n\n"
            'Each rewrite must have: "file_path", "section", "original" (set to ""), '
            '"updated" (the full content of the new file), and "reason".\n\n'
            "Respond with ONLY the JSON object, no markdown fences."
        )
        user_content = (
            f"## Project Repository\n{state.get('repo')}\n\n"
            f"## Discovered Code Symbols\n{symbol_desc}\n\n"
            "The repository currently has NO documentation. Please generate the initial set."
        )
    else:
        system_prompt = (
            "You are a documentation updater. Given code changes and existing "
            "documentation, propose specific documentation updates.\n\n"
            "Respond with a JSON object containing a \"rewrites\" array. Each rewrite has:\n"
            '- "file_path": the documentation file to update\n'
            '- "section": which section of the doc to modify\n'
            '- "original": the existing text to replace (or empty for new sections)\n'
            '- "updated": the new text to insert\n'
            '- "reason": brief explanation of why this change is needed\n\n'
            "Keep rewrites minimal and precise. Only update what's necessary.\n"
            "Respond with ONLY the JSON object, no markdown fences."
        )
        user_content = (
            f"## Change Summary\n{change_summary}\n\n"
            f"## Affected Code Symbols\n{symbol_desc}\n\n"
            f"## Existing Documentation\n{doc_context}"
        )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]

    try:
        response = await chat_completion(
            messages,
            temperature=0.2,
            max_tokens=2048,
            response_format={"type": "json_object"},
        )
        result = json.loads(response)
        raw_rewrites = result.get("rewrites", [])
        rewrites: list[DocRewrite] = [
            DocRewrite(
                file_path=r.get("file_path", ""),
                section=r.get("section", ""),
                original=r.get("original", ""),
                updated=r.get("updated", ""),
                reason=r.get("reason", ""),
            )
            for r in raw_rewrites
        ]
    except Exception as exc:
        logger.warning("Doc rewriting failed: %s", exc)
        rewrites = []

    logger.info("Generated %d doc rewrites", len(rewrites))
    return {"rewrites": rewrites}


# ── 6. Format Output ───────────────────────────────────
async def format_output_node(state: AgentState) -> dict:
    """Format the final output for PR creation.

    Generates a PR title and body from the accumulated state.
    """
    rewrites: list[DocRewrite] = state.get("rewrites", [])
    change_summary = state.get("change_summary", "")
    change_type = state.get("change_type", "unknown")
    repo = state.get("repo", "")
    head_sha = state.get("head_sha", "")[:7]

    if not rewrites:
        return {
            "pr_title": "",
            "pr_body": "No documentation updates needed.",
        }

    # Build PR title
    pr_title = f"docs: auto-update for {change_type} ({head_sha})"

    # Build PR body
    sections = [
        "## 📝 AutoDoc — Automated Documentation Update\n",
        f"**Change type:** `{change_type}`\n",
        f"**Summary:** {change_summary}\n",
        "### Proposed Changes\n",
    ]

    for i, rw in enumerate(rewrites, 1):
        sections.append(f"#### {i}. `{rw['file_path']}` — {rw['section']}")
        sections.append(f"**Reason:** {rw['reason']}\n")
        if rw["original"]:
            sections.append(f"<details><summary>Original</summary>\n\n```\n{rw['original']}\n```\n\n</details>\n")
        sections.append(f"**Updated:**\n```\n{rw['updated']}\n```\n")

    sections.append("\n---\n*Generated by [AutoDoc Agent](https://github.com/autodoc-agent)*")

    pr_body = "\n".join(sections)

    logger.info("Formatted PR: %s (%d rewrites)", pr_title, len(rewrites))

    return {
        "pr_title": pr_title,
        "pr_body": pr_body,
    }


# ── 7. Judge Rewrites (Sprint 4) ───────────────────────
async def judge_rewrites_node(state: AgentState) -> dict:
    """Score each rewrite using LLM-as-a-judge.

    Evaluates accuracy, relevance, completeness, and consistency.
    """
    from autodoc.agent.judge import evaluate_rewrites

    rewrites = state.get("rewrites", [])
    if not rewrites:
        return {
            "scored_rewrites": [],
            "confidence_scores": [],
            "avg_confidence": 0.0,
        }

    context = {
        "change_type": state.get("change_type", ""),
        "change_summary": state.get("change_summary", ""),
        "repo": state.get("repo", ""),
    }

    scored = await evaluate_rewrites(rewrites, context)
    scores = [s["confidence"] for s in scored]
    avg = sum(scores) / len(scores) if scores else 0.0

    logger.info(
        "Judge: %d rewrites scored, avg confidence %.3f",
        len(scored),
        avg,
    )

    return {
        "scored_rewrites": scored,
        "confidence_scores": scores,
        "avg_confidence": avg,
    }


# ── 8. Write-Back (Sprint 4) ───────────────────────────
async def writeback_node(state: AgentState) -> dict:
    """Create a GitHub PR with the scored documentation rewrites.

    Auto-merges if all rewrite confidence scores exceed the threshold.
    """
    from autodoc.github.pr_writer import create_documentation_pr

    scored_rewrites = state.get("scored_rewrites", [])
    pr_title = state.get("pr_title", "")
    pr_body = state.get("pr_body", "")
    repo = state.get("repo", "")
    head_sha = state.get("head_sha", "")
    token = state.get("github_token", "")

    if not scored_rewrites or not pr_title:
        logger.info("No rewrites to write back — skipping PR creation")
        return {
            "pr_result": {},
            "auto_merged": False,
        }

    try:
        pr_result = await create_documentation_pr(
            repo=repo,
            rewrites=scored_rewrites,
            token=token,
            head_sha=head_sha,
            pr_title=pr_title,
            pr_body=pr_body,
            auto_merge_threshold=settings.auto_merge_threshold,
        )

        logger.info(
            "PR created: %s (auto_merged=%s)",
            pr_result["pr_url"],
            pr_result["auto_merged"],
        )

        return {
            "pr_result": dict(pr_result),
            "auto_merged": pr_result["auto_merged"],
        }
    except Exception as exc:
        logger.error("Write-back failed: %s", exc)
        return {
            "pr_result": {},
            "auto_merged": False,
            "error": f"Write-back failed: {exc}",
        }
