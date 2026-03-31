"""FastAPI application entry point.

Provides the ``app`` instance used by ``uvicorn autodoc.main:app``.

Lifespan
--------
* **Startup** — initialises the event queue and spawns the background
  processor task.
* **Shutdown** — sends a shutdown sentinel to the queue and waits for
  the processor to drain gracefully.
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from autodoc import __version__
from autodoc.utils.queue import EventQueue
from autodoc.webhook.processor import process_events
from autodoc.webhook.router import router as webhook_router
from autodoc.api.router import router as api_router

logger = logging.getLogger(__name__)


# ── Logging setup ───────────────────────────────────────
def _configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ── Lifespan (startup / shutdown) ──────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage background tasks tied to the application lifecycle."""
    _configure_logging()
    logger.info("AutoDoc Agent v%s starting up …", __version__)

    # Ensure the singleton queue exists
    _queue = EventQueue()

    # Spawn the background event processor
    processor_task = asyncio.create_task(process_events(), name="event-processor")
    logger.info("Background event processor task created")

    yield  # ← app is now running and serving requests

    # ── Shutdown ────────────────────────────────────────
    logger.info("Shutting down — draining event queue …")
    await _queue.shutdown()

    # Give the processor a few seconds to finish current work
    try:
        await asyncio.wait_for(processor_task, timeout=10.0)
    except asyncio.TimeoutError:
        logger.warning("Processor did not stop in time — cancelling")
        processor_task.cancel()

    logger.info("AutoDoc Agent shut down cleanly")


# ── App factory ─────────────────────────────────────────
app = FastAPI(
    title="AutoDoc Agent",
    description="Autonomous AI agent that watches repos and auto-updates documentation",
    version=__version__,
    lifespan=lifespan,
)

# CORS — allow dashboard frontend (Sprint 5)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Tighten in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routes ──────────────────────────────────────────────
app.include_router(webhook_router)
app.include_router(api_router)


@app.get("/health", tags=["system"])
async def health_check() -> dict:
    """Liveness probe — returns current version and queue size."""
    queue = EventQueue()
    return {
        "status": "ok",
        "version": __version__,
        "queue_size": queue.qsize,
    }
