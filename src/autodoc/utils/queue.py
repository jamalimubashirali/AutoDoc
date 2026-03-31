"""Async event queue for decoupling webhook ingestion from processing."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


class EventQueue:
    """Singleton wrapper around asyncio.Queue for GitHubPushEvent objects.

    The queue decouples the webhook HTTP handler (producer) from the
    agent processing loop (consumer).  This ensures the webhook always
    returns 202 Accepted immediately without blocking on LLM calls.
    """

    _instance: EventQueue | None = None
    _queue: asyncio.Queue[Any | None]

    def __new__(cls, maxsize: int = 100) -> EventQueue:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._queue = asyncio.Queue(maxsize=maxsize)
            logger.info("EventQueue initialised (maxsize=%d)", maxsize)
        return cls._instance

    async def put(self, event: Any) -> None:
        """Enqueue an event for processing."""
        await self._queue.put(event)
        logger.debug("Event enqueued — queue size: %d", self._queue.qsize())

    async def get(self) -> Any | None:
        """Dequeue the next event.  Returns None on shutdown sentinel."""
        return await self._queue.get()

    async def shutdown(self) -> None:
        """Enqueue a None sentinel to signal the consumer to stop."""
        await self._queue.put(None)
        logger.info("Shutdown sentinel enqueued")

    @property
    def qsize(self) -> int:
        return self._queue.qsize()

    @classmethod
    def reset(cls) -> None:
        """Reset singleton — used in tests only."""
        cls._instance = None
