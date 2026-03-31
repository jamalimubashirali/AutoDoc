"""Tests for the async event queue."""

from __future__ import annotations

import asyncio

import pytest

from autodoc.utils.queue import EventQueue


@pytest.mark.asyncio
async def test_put_and_get():
    """Events should flow through the queue in FIFO order."""
    queue = EventQueue()
    await queue.put("event-1")
    await queue.put("event-2")

    assert await queue.get() == "event-1"
    assert await queue.get() == "event-2"


@pytest.mark.asyncio
async def test_shutdown_sentinel():
    """Shutdown should enqueue None sentinel."""
    queue = EventQueue()
    await queue.put("real-event")
    await queue.shutdown()

    assert await queue.get() == "real-event"
    assert await queue.get() is None  # sentinel


@pytest.mark.asyncio
async def test_qsize():
    """Queue size should reflect pending items."""
    queue = EventQueue()
    assert queue.qsize == 0
    await queue.put("event")
    assert queue.qsize == 1
    await queue.get()
    assert queue.qsize == 0
