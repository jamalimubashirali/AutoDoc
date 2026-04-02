"""Audit logger — appends structured JSON-lines to an audit file.

Each entry records agent execution metadata: repo, sha, change type,
confidence scores, PR URL, and auto-merge status.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_DEFAULT_AUDIT_PATH = "audit.jsonl"
_MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


class AuditLogger:
    """Thread-safe, file-based audit logger with auto-rotation and SSE broadcast.

    Parameters
    ----------
    path : str | Path
        Path to the JSONL audit file.
    max_size : int
        Maximum file size in bytes before rotation.
    """

    def __init__(
        self,
        path: str | Path = _DEFAULT_AUDIT_PATH,
        max_size: int = _MAX_FILE_SIZE,
    ) -> None:
        self._path = Path(path)
        self._max_size = max_size
        self._path.parent.mkdir(parents=True, exist_ok=True)
        # Active SSE queues
        self._listeners: list[asyncio.Queue[dict]] = []

    def subscribe(self) -> asyncio.Queue[dict]:
        """Subscribe to new audit log events (for SSE)."""
        q = asyncio.Queue()
        self._listeners.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict]) -> None:
        """Remove an SSE subscription."""
        if q in self._listeners:
            self._listeners.remove(q)

    def log(
        self,
        *,
        repo: str,
        sha: str,
        change_type: str,
        rewrites_count: int,
        confidence_scores: list[float],
        pr_url: str = "",
        pr_number: int = 0,
        auto_merged: bool = False,
        error: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict:
        """Append a single audit entry.

        Returns the entry dict for testing convenience.
        """
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "repo": repo,
            "sha": sha,
            "change_type": change_type,
            "rewrites_count": rewrites_count,
            "avg_confidence": (
                round(sum(confidence_scores) / len(confidence_scores), 3)
                if confidence_scores
                else 0.0
            ),
            "confidence_scores": [round(s, 3) for s in confidence_scores],
            "pr_url": pr_url,
            "pr_number": pr_number,
            "auto_merged": auto_merged,
        }

        if error:
            entry["error"] = error
        if extra:
            entry.update(extra)

        self._rotate_if_needed()
        self._append(entry)

        # Broadcast to all SSE listeners
        for q in self._listeners:
            try:
                q.put_nowait(entry)
            except asyncio.QueueFull:
                pass

        logger.info(
            "Audit logged: %s @ %s — %d rewrites, avg_conf=%.2f, pr=%s",
            repo,
            sha[:7],
            rewrites_count,
            entry["avg_confidence"],
            pr_url or "(none)",
        )

        return entry

    def _append(self, entry: dict) -> None:
        """Append a JSON line to the audit file."""
        with open(self._path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def _rotate_if_needed(self) -> None:
        """Rotate the file if it exceeds max size."""
        if not self._path.exists():
            return
        if self._path.stat().st_size >= self._max_size:
            ts = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
            # Add counter suffix to avoid same-second collisions
            counter = 0
            while True:
                suffix = f".{ts}" if counter == 0 else f".{ts}_{counter}"
                rotated = self._path.with_suffix(f"{suffix}.jsonl")
                if not rotated.exists():
                    break
                counter += 1
            self._path.replace(rotated)  # replace() works on Windows
            logger.info("Audit file rotated to %s", rotated)

    def read_entries(self, limit: int = 100) -> list[dict]:
        """Read the last N entries from the audit file (for dashboard)."""
        if not self._path.exists():
            return []

        entries = []
        with open(self._path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue

        return entries[-limit:]
