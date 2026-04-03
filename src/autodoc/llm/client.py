"""OpenRouter LLM client for chat completions and embeddings.

Uses LangChain for ChatOpenAI and direct httpx for embeddings.
Includes explicit retry logic for robustness on free-tier models.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx
from langchain_openai import ChatOpenAI
from autodoc.config import settings

logger = logging.getLogger(__name__)

# ── Singleton instances ─────────────────────────────────
_chat_model: ChatOpenAI | None = None


def _get_chat_model() -> ChatOpenAI:
    """Return a shared ChatOpenAI instance pointed at OpenRouter."""
    global _chat_model
    if _chat_model is None:
        if not settings.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not set.")
        _chat_model = ChatOpenAI(
            model=settings.chat_model,
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            default_headers={
                "HTTP-Referer": "https://github.com/autodoc-agent",
                "X-Title": "AutoDoc Agent",
            },
            max_retries=0,  # We handle retries manually for better logging
        )
    return _chat_model


def reset_client() -> None:
    """Reset the singletons — for tests only."""
    global _chat_model
    _chat_model = None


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
    """Send a chat completion request and return the assistant message with manual retries."""
    
    # Configure the effective LLM
    if model or temperature != 0.3 or max_tokens != 2048 or response_format:
        llm = ChatOpenAI(
            model=model or settings.chat_model,
            temperature=temperature,
            max_tokens=max_tokens,
            model_kwargs={"response_format": response_format} if response_format else {},
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            max_retries=0,
        )
    else:
        llm = _get_chat_model()

    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            response = await llm.ainvoke(messages)
            content = str(response.content).strip()
            
            # Sanitize JSON: Strip markdown fences if present
            if content.startswith("```"):
                lines = content.splitlines()
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                content = "\n".join(lines).strip()

            if not content and response_format:
                raise ValueError("Empty response received from LLM")

            logger.debug("Chat completion OK — model=%s", model or settings.chat_model)
            return content

        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Chat completion attempt %d/%d failed: %s%s",
                attempt,
                retries,
                exc,
                f" — retrying in {attempt*2}s" if attempt < retries else ""
            )
            if attempt < retries:
                await asyncio.sleep(attempt * 2)

    raise RuntimeError(f"Chat completion failed after {retries} attempts: {last_exc}")


# ── Embeddings ──────────────────────────────────────────
async def embed_texts(
    texts: list[str],
    *,
    model: str | None = None,
    retries: int = 3,
) -> list[list[float]]:
    """Generate embeddings for a batch of texts using direct httpx calls to OpenRouter."""
    
    url = f"{settings.openrouter_base_url}/embeddings"
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/autodoc-agent",
        "X-Title": "AutoDoc Agent",
    }
    
    payload = {
        "model": model or settings.embedding_model,
        "input": texts,
        "encoding_format": "float",
    }

    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
                
                # Robust parsing of OpenRouter's response
                if "data" not in data or data["data"] is None:
                    error_info = data.get("error", {})
                    error_msg = error_info.get("message", "Unknown provider error")
                    raise ValueError(f"No embedding data received: {error_msg}")
                
                # Extract embeddings and ensure they match the input order
                raw_data = data["data"]
                # Sort by index just in case provider returns out of order
                sorted_data = sorted(raw_data, key=lambda x: x.get("index", 0))
                embeddings = [item["embedding"] for item in sorted_data]
                
                if len(embeddings) != len(texts):
                    raise ValueError(f"Expected {len(texts)} embeddings, got {len(embeddings)}")

                logger.debug(
                    "Embeddings OK — model=%s  count=%d",
                    payload["model"],
                    len(embeddings),
                )
                return embeddings

        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Embedding attempt %d/%d failed: %s%s",
                attempt,
                retries,
                exc,
                f" — retrying in {attempt*2}s" if attempt < retries else ""
            )
            if attempt < retries:
                await asyncio.sleep(attempt * 2)

    raise RuntimeError(f"Embedding failed after {retries} attempts: {last_exc}")


async def embed_text(text: str, **kwargs) -> list[float]:
    """Embed a single text string."""
    results = await embed_texts([text], **kwargs)
    return results[0]
