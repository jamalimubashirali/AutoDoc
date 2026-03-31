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
from autodoc.webhook.models import GitHubPushEvent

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

    repo = event.repository.full_name
    sha = event.after

    # ── Idempotency check ───────────────────────────────
    if _idempotency.is_duplicate(repo, sha):
        logger.info("Skipping duplicate event: %s @ %s", repo, sha[:7])
        return
    _idempotency.mark_processed(repo, sha)

    logger.info("=" * 60)
    logger.info("PROCESSING PUSH EVENT")
    logger.info("  Repo    : %s", repo)
    logger.info("  Branch  : %s", event.branch)
    logger.info("  Commit  : %s", sha)
    logger.info("  Author  : %s", event.sender.login)
    logger.info("  Files   : %s", event.all_changed_files)

    result = await run_agent(event)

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
        repo=repo,
        sha=sha,
        change_type=change_type,
        rewrites_count=len(rewrites),
        confidence_scores=[s.get("confidence", 0.0) for s in scored_rewrites],
        pr_url=pr_result.get("pr_url", ""),
        pr_number=pr_result.get("pr_number", 0),
        auto_merged=pr_result.get("auto_merged", False),
        error=error,
    )
