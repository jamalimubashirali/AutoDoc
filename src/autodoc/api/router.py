"""FastAPI router for the React Dashboard backend.

Provides endpoints for health, historical audit logs, aggregate stats,
and real-time Server-Sent Events (SSE).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

# Use the singleton instance from the processor module
# to ensure we read from/subscribe to the active logger.
from autodoc.webhook.processor import _audit as audit_logger


router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Basic health check endpoint."""
    return {"status": "ok"}


@router.get("/audit")
async def get_audit_logs(limit: int = 100) -> list[dict[str, Any]]:
    """Get the most recent N audit log entries."""
    return audit_logger.read_entries(limit=limit)


@router.get("/stats")
async def get_stats() -> dict[str, Any]:
    """Calculate aggregate statistics from all available audit logs."""
    # Note: In production with Redis/DB, this would be a real aggregation query.
    # For now, we compute stats by reading the local JSONL files up to a limit.
    entries = audit_logger.read_entries(limit=1000)
    
    total_prs = sum(1 for e in entries if e.get("pr_url"))
    total_auto_merged = sum(1 for e in entries if e.get("auto_merged"))
    
    scores = []
    for e in entries:
        sc = e.get("avg_confidence", 0.0)
        if sc > 0:
            scores.append(sc)
            
    avg_confidence = sum(scores) / len(scores) if scores else 0.0

    # Agent Health is a simple heuristic: 100 if we have auto-merged frequently
    # relative to PRs, down to a base if we have any errors. This is purely for UI.
    health_score = 100
    errors = sum(1 for e in entries if e.get("error"))
    health_score = max(0, health_score - (errors * 10))

    return {
        "total_prs": total_prs,
        "auto_merge_rate": (total_auto_merged / total_prs * 100) if total_prs > 0 else 0.0,
        "avg_confidence": round(avg_confidence, 2),
        "health_score": health_score,
        "total_events": len(entries)
    }


async def _sse_generator(request: Request):
    """Generator for Server-Sent Events (SSE)."""
    queue = audit_logger.subscribe()
    try:
        while True:
            # Check if client disconnected
            if await request.is_disconnected():
                break
                
            try:
                # Wait for a new event (with timeout to occasionally check disconnect)
                event = await asyncio.wait_for(queue.get(), timeout=2.0)
                # Format as SSE: data: <json>\n\n
                yield f"data: {json.dumps(event)}\n\n"
            except asyncio.TimeoutError:
                # Just loop around to check disconnect
                continue
    finally:
        audit_logger.unsubscribe(queue)


@router.get("/events")
async def sse_events(request: Request):
    """SSE endpoint broadcasting live agent activity."""
    return StreamingResponse(
        _sse_generator(request),
        media_type="text/event-stream"
    )
