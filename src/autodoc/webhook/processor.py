"""Background event processor — consumes events from the async queue.

Invokes the LangGraph agent pipeline for each push event with
idempotency checking and audit logging (Sprint 4).
"""

from __future__ import annotations

import asyncio
import logging

from autodoc.utils.audit import AuditLogger
from autodoc.utils.idempotency import IdempotencyGuard
from autodoc.utils.queue import EventQueue
from autodoc.utils.repository import ensure_local_repo
from autodoc.webhook.models import GitHubPushEvent
from autodoc.rag.store import VectorStore
from autodoc.rag.indexer import index_repository, delta_index

logger = logging.getLogger(__name__)

# Module-level singletons
_idempotency = IdempotencyGuard()
_audit = AuditLogger()


async def process_events() -> None:
    """Continuously consume events from the queue and process them.

    Runs as a background ``asyncio.Task`` started in the app lifespan.
    Exits cleanly when a ``None`` sentinel is received (shutdown signal).
    """
    queue = EventQueue()
    logger.info("Event processor started — waiting for events…")

    while True:
        event = await queue.get()

        # Shutdown sentinel
        if event is None:
            logger.info("Received shutdown sentinel — event processor stopping")
            break

        if not isinstance(event, GitHubPushEvent):
            logger.warning("Unexpected event type in queue: %s", type(event))
            continue

        try:
            await _handle_push_event(event)
        except Exception:
            logger.exception(
                "Error processing push event for %s @ %s",
                event.repository.full_name,
                event.short_sha,
            )


async def _handle_push_event(event: GitHubPushEvent) -> None:
    """Process a single push event via the LangGraph agent pipeline."""
    from autodoc.agent.graph import run_agent

    repo_full_name = event.repository.full_name
    sha = event.after

    # ── 1. Ensure Local Repository (Sprint 6) ───────────
    try:
        repo_path = await ensure_local_repo(repo_full_name, event.repository.clone_url)
    except Exception as exc:
        logger.error("Failed to setup repository %s: %s", repo_full_name, exc)
        return

    # ── 2. One-time setup / Indexing (Sprint 6) ─────────
    # Use repo-specific collection for isolation (Sprint 6 Fix)
    collection_name = repo_full_name.replace("/", "_").replace(".", "_")
    if len(collection_name) > 63:
        collection_name = collection_name[:63]
    
    store = VectorStore(collection_name=collection_name)
    repo_indexed = store.count > 0
    
    if not repo_indexed:
        logger.info("Initializing first-time scan for %s (collection: %s) …", repo_full_name, collection_name)
        await index_repository(str(repo_path), store)
    
    # ── 3. Detect Proactive Bootstrapping (Sprint 6) ────
    # Check if there's any documentation in the local repository.
    # Exclude dotfiles and common non-doc folders.
    md_files = [f for f in repo_path.rglob("*.md") if ".github" not in str(f) and "node_modules" not in str(f)]
    # We trigger bootstrapping if NO README.md exists in root OR zero docs total
    has_readme = (repo_path / "README.md").exists() or (repo_path / "readme.md").exists()
    is_bootstrapping = not has_readme or len(md_files) == 0
    
    if is_bootstrapping:
        logger.info("Missing README or documentation — triggering proactive bootstrapping for %s", repo_full_name)

    # ── 4. Delta Indexing ───────────────────────────────
    # Update index for changed files in this push
    await delta_index(event.all_changed_files, str(repo_path), store)

    # ── Idempotency check ───────────────────────────────
    if _idempotency.is_duplicate(repo_full_name, sha):
        logger.info("Skipping duplicate event: %s @ %s", repo_full_name, sha[:7])
        return
    _idempotency.mark_processed(repo_full_name, sha)

    logger.info("=" * 60)
    logger.info("PROCESSING PUSH EVENT")
    logger.info("  Repo    : %s", repo_full_name)
    logger.info("  Branch  : %s", event.branch)
    logger.info("  Commit  : %s", sha)
    logger.info("  Author  : %s", event.sender.login)
    logger.info("  Files   : %s", event.all_changed_files)

    result = await run_agent(
        event, 
        repo_path=str(repo_path),
        is_bootstrapping=is_bootstrapping
    )

    # ── Log results ─────────────────────────────────────
    change_type = result.get("change_type", "unknown")
    rewrites = result.get("rewrites", [])
    scored_rewrites = result.get("scored_rewrites", [])
    pr_result = result.get("pr_result", {})
    error = result.get("error")

    logger.info("-" * 60)
    logger.info("AGENT RESULT")
    logger.info("  Change type : %s", change_type)
    logger.info("  Doc impact  : %s", result.get("doc_impact", "?"))
    logger.info("  Rewrites    : %d", len(rewrites))
    logger.info("  Avg conf    : %.3f", result.get("avg_confidence", 0.0))

    if error:
        logger.error("  Error       : %s", error)

    if pr_result.get("pr_url"):
        logger.info("  PR URL      : %s", pr_result["pr_url"])
        logger.info("  Auto-merged : %s", pr_result.get("auto_merged", False))

    for i, rw in enumerate(scored_rewrites, 1):
        logger.info(
            "  Rewrite %d: %s [%.2f] — %s",
            i,
            rw.get("file_path", ""),
            rw.get("confidence", 0.0),
            rw.get("reason", ""),
        )

    logger.info("=" * 60)

    # ── Audit log ───────────────────────────────────────
    _audit.log(
        repo=repo_full_name,
        sha=sha,
        change_type=change_type,
        rewrites_count=len(rewrites),
        confidence_scores=[s.get("confidence", 0.0) for s in scored_rewrites],
        pr_url=pr_result.get("pr_url", ""),
        pr_number=pr_result.get("pr_number", 0),
        auto_merged=pr_result.get("auto_merged", False),
        error=error,
    )
