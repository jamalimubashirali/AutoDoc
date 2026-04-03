"""OpenRouter LLM client for chat completions and embeddings.

Uses the OpenAI-compatible API at ``https://openrouter.ai/api/v1`` so we
can leverage the standard ``openai`` Python SDK as a drop-in client.

Models (free tier)
------------------
* Chat:      minimax/minimax-m2.5:free
* Embedding: nvidia/llama-nemotron-embed-vl-1b-v2:free
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_openai import ChatOpenAI, OpenAIEmbeddings

from autodoc.config import settings

logger = logging.getLogger(__name__)

# ── Singleton instances ─────────────────────────────────
_chat_model: ChatOpenAI | None = None
_embedding_model: OpenAIEmbeddings | None = None


def _get_chat_model() -> ChatOpenAI:
    """Return a shared ChatOpenAI instance pointed at OpenRouter."""
    global _chat_model
    if _chat_model is None:
        if not settings.openrouter_api_key:
            raise RuntimeError(
                "OPENROUTER_API_KEY is not set. "
                "Add it to your .env file (get one at https://openrouter.ai/keys)."
            )
        _chat_model = ChatOpenAI(
            model=settings.chat_model,
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            default_headers={
                "HTTP-Referer": "https://github.com/autodoc-agent",
                "X-Title": "AutoDoc Agent",
            },
        )
    return _chat_model


def _get_embedding_model() -> OpenAIEmbeddings:
    """Return a shared OpenAIEmbeddings instance pointed at OpenRouter."""
    global _embedding_model
    if _embedding_model is None:
        if not settings.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not set.")
        
        # OpenRouter requires encoding_format="float" for many embedding models
        # when using the OpenAI-compatible endpoint.
        _embedding_model = OpenAIEmbeddings(
            model=settings.embedding_model,
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            model_kwargs={"encoding_format": "float"},
        )
    return _embedding_model


def reset_client() -> None:
    """Reset the singletons — for tests only."""
    global _chat_model, _embedding_model
    _chat_model = None
    _embedding_model = None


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

    This uses LangChain's ChatOpenAI internally.
    """
    llm = _get_chat_model()
    
    # Apply overrides if provided
    llm_to_use = llm
    if model or temperature != 0.3 or max_tokens != 2048 or response_format:
        llm_to_use = ChatOpenAI(
            model=model or settings.chat_model,
            temperature=temperature,
            max_tokens=max_tokens,
            model_kwargs={"extra_body": {"response_format": response_format}} if response_format else {},
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
        )

    # Convert dict messages to LangChain format if needed
    # Note: ChatOpenAI.ainvoke can handle list of dicts or BaseMessages
    try:
        response = await llm_to_use.ainvoke(messages)
        content = str(response.content)
        logger.debug("Chat completion OK — model=%s", model or settings.chat_model)
        return content
    except Exception as exc:
        logger.warning("Chat completion failed: %s", exc)
        raise RuntimeError(f"Chat completion failed: {exc}")


# ── Embeddings ──────────────────────────────────────────
async def embed_texts(
    texts: list[str],
    *,
    model: str | None = None,
    retries: int = 3,
) -> list[list[float]]:
    """Generate embeddings for a batch of texts using LangChain's OpenAIEmbeddings."""
    embedder = _get_embedding_model()
    
    # Apply model override if provided
    if model and model != settings.embedding_model:
        embedder = OpenAIEmbeddings(
            model=model,
            openai_api_key=settings.openrouter_api_key,
            openai_api_base=settings.openrouter_base_url,
            model_kwargs={"encoding_format": "float"},
        )

    try:
        embeddings = await embedder.aembed_documents(texts)
        logger.debug(
            "Embeddings OK — model=%s  count=%d",
            model or settings.embedding_model,
            len(embeddings),
        )
        return embeddings
    except Exception as exc:
        logger.error("Embedding generation failed: %s", exc)
        raise RuntimeError(f"Embedding failed: {exc}")


async def embed_text(text: str, **kwargs) -> list[float]:
    """Embed a single text string."""
    results = await embed_texts([text], **kwargs)
    return results[0]
