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
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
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
    """Send a chat completion request with automatic fallback to a stable model."""
    
    primary_model = model or settings.chat_model
    fallback_model = settings.fallback_chat_model
    
    # List of models to try in order
    models_to_try = [primary_model]
    if fallback_model and fallback_model != primary_model:
        models_to_try.append(fallback_model)

    last_exc = None
    
    for current_model in models_to_try:
        llm = ChatOpenAI(
            model=current_model,
            temperature=temperature,
            max_tokens=max_tokens,
            model_kwargs={"response_format": response_format} if response_format else {},
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            max_retries=0,
        )

        for attempt in range(1, retries + 1):
            try:
                response = await llm.ainvoke(messages)
                content = str(response.content).strip()
                
                # Sanitize JSON
                if content.startswith("```"):
                    lines = content.splitlines()
                    if lines[0].startswith("```"):
                        lines = lines[1:]
                    if lines and lines[-1].startswith("```"):
                        lines = lines[:-1]
                    content = "\n".join(lines).strip()

                if not content:
                    raise ValueError(f"Empty response from {current_model}")

                logger.info("Chat completion OK — model=%s", current_model)
                return content

            except Exception as exc:
                last_exc = exc
                logger.warning(
                    "Chat completion attempt %d/%d failed for %s: %s",
                    attempt, retries, current_model, exc
                )
                if attempt < retries:
                    # Exponential backoff with jitter
                    await asyncio.sleep(attempt * 2 + (0.5 if attempt > 1 else 0))

        logger.info("Retries exhausted for %s", current_model)

    # ── Final Native Google Fallback (Sprint 6 Cleanup) ──
    if settings.google_api_key:
        logger.info("All OpenRouter attempts failed, trying native Google fallback...")
        try:
            google_llm = ChatGoogleGenerativeAI(
                model=settings.fallback_chat_model,
                google_api_key=settings.google_api_key,
                temperature=temperature,
                max_output_tokens=max_tokens,
            )
            response = await google_llm.ainvoke(messages)
            content = str(response.content).strip()
            if content:
                logger.info("Native Google fallback OK — model=%s", settings.fallback_chat_model)
                return content
        except Exception as google_exc:
            logger.warning("Native Google fallback also failed: %s", google_exc)
    else:
        logger.warning("All OpenRouter attempts failed and no Google API key provided.")

    raise RuntimeError(f"Chat completion failed for all models. Last error: {last_exc}")


# ── Embeddings ──────────────────────────────────────────
async def embed_texts(
    texts: list[str],
    *,
    model: str | None = None,
    retries: int = 3,
) -> list[list[float]]:
    """Generate embeddings with automatic fallback."""
    
    current_model = model or settings.embedding_model

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/autodoc-agent",
        "X-Title": "AutoDoc Agent",
    }
    
    url = f"{settings.openrouter_base_url}/embeddings"
    payload = {
        "model": current_model,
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
                
                if "data" not in data or not data["data"]:
                    error_msg = data.get("error", {}).get("message", "Empty response")
                    raise ValueError(f"Embedding failed for {current_model}: {error_msg}")
                
                raw_data = data["data"]
                sorted_data = sorted(raw_data, key=lambda x: x.get("index", 0))
                embeddings = [item["embedding"] for item in sorted_data]
                
                if len(embeddings) != len(texts):
                    raise ValueError(f"Expected {len(texts)}, got {len(embeddings)}")

                logger.info("Embeddings OK — model=%s count=%d", current_model, len(embeddings))
                return embeddings

        except Exception as exc:
            last_exc = exc
            logger.warning(
                "Embedding attempt %d/%d failed for %s: %s",
                attempt, retries, current_model, exc
            )
            if attempt < retries:
                await asyncio.sleep(attempt * 2)

    raise RuntimeError(f"Embedding failed after {retries} attempts: {last_exc}")


async def embed_text(text: str, **kwargs) -> list[float]:
    """Embed a single text string."""
    results = await embed_texts([text], **kwargs)
    return results[0]
