"""Idempotency guard — prevents duplicate processing of the same push event.

Uses an in-memory LRU-bounded set of ``(repo, head_sha)`` tuples.
"""

from __future__ import annotations

import logging
from collections import OrderedDict

logger = logging.getLogger(__name__)


class IdempotencyGuard:
    """In-memory deduplication guard for webhook events.

    Parameters
    ----------
    max_size : int
        Maximum number of entries to retain (LRU eviction).
    """

    def __init__(self, max_size: int = 1000) -> None:
        self._seen: OrderedDict[tuple[str, str], bool] = OrderedDict()
        self._max_size = max_size

    def is_duplicate(self, repo: str, sha: str) -> bool:
        """Return True if this (repo, sha) pair was already processed."""
        key = (repo, sha)
        if key in self._seen:
            logger.debug("Duplicate event: %s @ %s", repo, sha[:7])
            return True
        return False

    def mark_processed(self, repo: str, sha: str) -> None:
        """Mark a (repo, sha) pair as processed."""
        key = (repo, sha)
        self._seen[key] = True
        self._seen.move_to_end(key)

        # LRU eviction
        while len(self._seen) > self._max_size:
            evicted = self._seen.popitem(last=False)
            logger.debug("Evicted oldest entry: %s", evicted[0])

    @property
    def size(self) -> int:
        """Number of entries currently stored."""
        return len(self._seen)

    def clear(self) -> None:
        """Clear all entries."""
        self._seen.clear()
