"""OpenRouter LLM client for chat completions and embeddings.

Uses the OpenAI-compatible API at ``https://openrouter.ai/api/v1`` so we
can leverage the standard ``openai`` Python SDK as a drop-in client.

Models (free tier)
------------------
* Chat:      minimax/minimax-m2.5:free
* Embedding: nvidia/llama-nemotron-embed-vl-1b-v2:free
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from openai import AsyncOpenAI

from autodoc.config import settings

logger = logging.getLogger(__name__)

# ── Singleton client ────────────────────────────────────
_client: AsyncOpenAI | None = None


def get_client() -> AsyncOpenAI:
    """Return a shared AsyncOpenAI client pointed at OpenRouter."""
    global _client
    if _client is None:
        if not settings.openrouter_api_key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not set. "
                "Add it to your .env file (get one at https://openrouter.ai/keys)."
            )
        _client = AsyncOpenAI(
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
            default_headers={
                "HTTP-Referer": "https://github.com/autodoc-agent",
                "X-Title": "AutoDoc Agent",
            },
        )
        logger.info(
            "OpenRouter client initialized — chat=%s  embed=%s",
            settings.chat_model,
            settings.embedding_model,
        )
    return _client


def reset_client() -> None:
    """Reset the singleton — for tests only."""
    global _client
    _client = None


# ── Chat completion ─────────────────────────────────────
async def chat_completion(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
    response_format: dict | None = None,
    retries: int = 3,
) -> str:
    """Send a chat completion request and return the assistant message.

    Parameters
    ----------
    messages:
        OpenAI-format message list (role + content).
    model:
        Model override; defaults to ``settings.chat_model``.
    temperature:
        Sampling temperature.
    max_tokens:
        Maximum tokens in the response.
    response_format:
        Optional structured output format (e.g. ``{"type": "json_object"}``).
    retries:
        Number of retry attempts with exponential back-off.

    Returns
    -------
    str
        The assistant's response text.
    """
    client = get_client()
    model = model or settings.chat_model

    kwargs: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format:
        kwargs["response_format"] = response_format

    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = await client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content or ""
            logger.debug(
                "Chat completion OK — model=%s tokens=%s",
                model,
                response.usage.total_tokens if response.usage else "?",
            )
            return content
        except Exception as exc:
            last_error = exc
            wait = 2 ** attempt
            logger.warning(
                "Chat completion attempt %d/%d failed: %s — retrying in %ds",
                attempt,
                retries,
                exc,
                wait,
            )
            await asyncio.sleep(wait)

    raise RuntimeError(f"Chat completion failed after {retries} attempts: {last_error}")


# ── Embeddings ──────────────────────────────────────────
async def embed_texts(
    texts: list[str],
    *,
    model: str | None = None,
    retries: int = 3,
) -> list[list[float]]:
    """Generate embeddings for a batch of texts.

    Parameters
    ----------
    texts:
        List of strings to embed.
    model:
        Model override; defaults to ``settings.embedding_model``.
    retries:
        Number of retry attempts.

    Returns
    -------
    list[list[float]]
        One embedding vector per input text, ordered to match input.
    """
    client = get_client()
    model = model or settings.embedding_model

    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            response = await client.embeddings.create(
                model=model,
                input=texts,
            )
            # Sort by index to guarantee order matches input
            embeddings = [item.embedding for item in sorted(response.data, key=lambda x: x.index)]
            logger.debug(
                "Embeddings OK — model=%s  count=%d  dim=%d",
                model,
                len(embeddings),
                len(embeddings[0]) if embeddings else 0,
            )
            return embeddings
        except Exception as exc:
            last_error = exc
            wait = 2 ** attempt
            logger.warning(
                "Embedding attempt %d/%d failed: %s — retrying in %ds",
                attempt,
                retries,
                exc,
                wait,
            )
            await asyncio.sleep(wait)

    raise RuntimeError(f"Embedding failed after {retries} attempts: {last_error}")


async def embed_text(text: str, **kwargs) -> list[float]:
    """Embed a single text string.  Convenience wrapper around embed_texts."""
    results = await embed_texts([text], **kwargs)
    return results[0]
