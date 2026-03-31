"""Webhook API router — receives GitHub push events.

Flow
----
1. Read raw request body (bytes)
2. Verify HMAC-SHA256 signature → 401 on failure
3. Check ``X-GitHub-Event`` header — only process ``push``
4. Parse body into ``GitHubPushEvent``
5. Enqueue event for async processing
6. Return **202 Accepted** immediately
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, HTTPException, Request

from autodoc.config import settings
from autodoc.utils.queue import EventQueue
from autodoc.webhook.models import GitHubPushEvent
from autodoc.webhook.security import verify_signature

logger = logging.getLogger(__name__)

router = APIRouter(tags=["webhook"])


@router.post("/webhook", status_code=202)
async def receive_webhook(request: Request) -> dict:
    """Receive a GitHub webhook event.

    Returns 202 Accepted for valid push events, 200 OK for pings and
    other event types, or 401 Unauthorized for invalid signatures.
    """
    # ── 1. Read raw body for HMAC verification ──────────
    body = await request.body()

    # ── 2. Verify HMAC signature ────────────────────────
    signature = request.headers.get("X-Hub-Signature-256")
    verify_signature(body, signature, settings.github_webhook_secret)

    # ── 3. Check event type ─────────────────────────────
    event_type = request.headers.get("X-GitHub-Event", "")

    if event_type == "ping":
        logger.info("Received GitHub ping event — responding OK")
        return {"status": "pong"}

    if event_type != "push":
        logger.info("Ignoring non-push event: %s", event_type)
        return {"status": "ignored", "event": event_type}

    # ── 4. Parse payload ────────────────────────────────
    try:
        payload = json.loads(body)
        event = GitHubPushEvent(**payload)
    except (json.JSONDecodeError, Exception) as exc:
        logger.error("Failed to parse push event payload: %s", exc)
        raise HTTPException(status_code=400, detail="Invalid payload") from exc

    logger.info(
        "Push event received — repo=%s branch=%s commit=%s files_changed=%d",
        event.repository.full_name,
        event.branch,
        event.short_sha,
        len(event.all_changed_files),
    )

    # ── 5. Enqueue for async processing ─────────────────
    queue = EventQueue()
    await queue.put(event)

    # ── 6. Respond immediately ──────────────────────────
    return {
        "status": "accepted",
        "commit": event.short_sha,
        "repo": event.repository.full_name,
        "branch": event.branch,
        "files_changed": len(event.all_changed_files),
    }
