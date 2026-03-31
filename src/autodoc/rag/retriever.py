"""High-level RAG retriever.

Builds a contextual query from the code diff and retrieves the most
relevant documentation chunks from the vector store using MMR.
"""

from __future__ import annotations

import logging

from autodoc.llm.client import embed_text
from autodoc.rag.chunker import DocChunk
from autodoc.rag.store import VectorStore

logger = logging.getLogger(__name__)


async def retrieve_relevant_docs(
    query: str,
    store: VectorStore,
    *,
    top_k: int = 5,
    fetch_k: int = 20,
    lambda_mult: float = 0.5,
    file_filter: str | None = None,
) -> list[DocChunk]:
    """Retrieve documentation chunks relevant to a query.

    Parameters
    ----------
    query :
        Natural language query or code context string describing what changed.
    store :
        The VectorStore to search.
    top_k :
        Number of results to return.
    fetch_k :
        Number of candidates to fetch before MMR re-ranking.
    lambda_mult :
        MMR trade-off (0 = diversity, 1 = relevance).
    file_filter :
        Optional file path to restrict results to.

    Returns
    -------
    list[DocChunk]
        Top-k relevant doc chunks, MMR-ranked.
    """
    # Embed the query
    query_embedding = await embed_text(query)

    # Build metadata filter
    where = {"file_path": file_filter} if file_filter else None

    # Retrieve with MMR
    chunks = store.query_mmr(
        query_embedding=query_embedding,
        top_k=top_k,
        fetch_k=fetch_k,
        lambda_mult=lambda_mult,
        where=where,
    )

    logger.info(
        "Retrieved %d docs for query (%.50s…) — top_k=%d",
        len(chunks),
        query,
        top_k,
    )
    return chunks


def build_retrieval_query(
    changed_symbols: list[str],
    changed_files: list[str],
    change_type: str = "",
    commit_message: str = "",
) -> str:
    """Build a retrieval query string from diff context.

    Combines symbol names, file paths, change type, and commit message
    into a single query that the embedding model can use to find
    relevant documentation sections.
    """
    parts: list[str] = []

    if change_type:
        parts.append(f"Change type: {change_type}")

    if commit_message:
        parts.append(f"Commit: {commit_message}")

    if changed_symbols:
        parts.append(f"Changed symbols: {', '.join(changed_symbols)}")

    if changed_files:
        parts.append(f"Changed files: {', '.join(changed_files)}")

    query = ". ".join(parts)
    logger.debug("Built retrieval query: %s", query)
    return query
