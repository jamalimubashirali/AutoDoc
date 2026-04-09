"""ChromaDB vector store wrapper.

Provides a clean interface over ChromaDB for adding, querying, and
deleting document chunks with their embeddings.  Supports MMR
(Maximal Marginal Relevance) retrieval for diverse results.
"""

from __future__ import annotations

import logging
import math
import sys
from pathlib import Path

# Override sqlite3 with pysqlite3 for ChromaDB compatibility in Docker (Linux)
try:
    __import__('pysqlite3')
    sys.modules['sqlite3'] = sys.modules.pop('pysqlite3')
except ImportError:
    pass

import chromadb
from chromadb.config import Settings as ChromaSettings

from autodoc.config import settings
from autodoc.rag.chunker import DocChunk

logger = logging.getLogger(__name__)

DEFAULT_PERSIST_DIR = "./chroma_data"
DEFAULT_COLLECTION = "autodoc_docs"


class VectorStore:
    """Wrapper around a ChromaDB persistent collection."""

    def __init__(
        self,
        collection_name: str = DEFAULT_COLLECTION,
        persist_directory: str | None = None,
    ):
        persist_directory = persist_directory or settings.chroma_storage_path
        self._persist_dir = persist_directory
        Path(persist_directory).mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "VectorStore ready — collection=%s  docs=%d  dir=%s",
            collection_name,
            self._collection.count(),
            persist_directory,
        )

    @property
    def count(self) -> int:
        return self._collection.count()

    def add_documents(
        self,
        chunks: list[DocChunk],
        embeddings: list[list[float]],
    ) -> None:
        """Add chunks with pre-computed embeddings to the collection.

        Parameters
        ----------
        chunks :
            Document chunks to store.
        embeddings :
            Corresponding embedding vectors (must match chunks length).
        """
        if not chunks:
            return

        ids = [f"{c.file_path}::{c.chunk_index}" for c in chunks]
        documents = [c.content for c in chunks]
        metadatas = [c.metadata for c in chunks]

        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        logger.info("Upserted %d chunks into vector store", len(chunks))

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        where: dict | None = None,
    ) -> list[DocChunk]:
        """Query the vector store for similar chunks.

        Parameters
        ----------
        query_embedding :
            The query vector.
        top_k :
            Number of results to return.
        where :
            Optional metadata filter.

        Returns
        -------
        list[DocChunk]
            Ranked results as DocChunk objects.
        """
        kwargs: dict = {
            "query_embeddings": [query_embedding],
            "n_results": min(top_k, self._collection.count() or 1),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = self._collection.query(**kwargs)

        chunks: list[DocChunk] = []
        if results["documents"] and results["metadatas"]:
            for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
                chunks.append(DocChunk(content=doc, metadata=meta or {}))

        logger.debug("Query returned %d results", len(chunks))
        return chunks

    def query_mmr(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        fetch_k: int = 20,
        lambda_mult: float = 0.5,
        where: dict | None = None,
    ) -> list[DocChunk]:
        """Query with Maximal Marginal Relevance for diverse results.

        Fetches ``fetch_k`` candidates, then selects ``top_k`` that
        balance relevance and diversity.

        Parameters
        ----------
        lambda_mult :
            0 = max diversity, 1 = max relevance.
        """
        # Fetch more candidates than needed
        kwargs: dict = {
            "query_embeddings": [query_embedding],
            "n_results": min(fetch_k, self._collection.count() or 1),
            "include": ["documents", "metadatas", "embeddings", "distances"],
        }
        if where:
            kwargs["where"] = where

        results = self._collection.query(**kwargs)

        if not results["documents"] or not results["documents"][0]:
            return []

        docs = results["documents"][0]
        metas = results["metadatas"][0] if results["metadatas"] else [{}] * len(docs)
        embeds = results["embeddings"][0] if results["embeddings"] else []

        if len(embeds) == 0:
            # Fallback to regular query if embeddings not returned
            return self.query(query_embedding, top_k, where)

        # MMR selection
        selected_indices = _mmr_select(
            query_embedding=query_embedding,
            candidate_embeddings=embeds,
            top_k=top_k,
            lambda_mult=lambda_mult,
        )

        chunks = [
            DocChunk(content=docs[i], metadata=metas[i] or {})
            for i in selected_indices
        ]
        logger.debug("MMR query returned %d results (from %d candidates)", len(chunks), len(docs))
        return chunks

    def delete_by_file(self, file_path: str) -> None:
        """Delete all chunks associated with a file path."""
        self._collection.delete(where={"file_path": file_path})
        logger.info("Deleted chunks for file: %s", file_path)

    def reset(self) -> None:
        """Delete all data in the collection — use with caution."""
        self._client.delete_collection(self._collection.name)
        self._collection = self._client.get_or_create_collection(
            name=self._collection.name,
            metadata={"hnsw:space": "cosine"},
        )
        logger.warning("Vector store reset — all data deleted")


# ── MMR helper ──────────────────────────────────────────
def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(x * x for x in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _mmr_select(
    query_embedding: list[float],
    candidate_embeddings: list[list[float]],
    top_k: int,
    lambda_mult: float,
) -> list[int]:
    """Maximal Marginal Relevance selection.

    Greedily selects candidates that are both relevant to the query
    and diverse from already-selected candidates.
    """
    if len(candidate_embeddings) == 0:
        return []

    # Relevance scores
    relevance = [_cosine_similarity(query_embedding, c) for c in candidate_embeddings]

    selected: list[int] = []
    remaining = list(range(len(candidate_embeddings)))

    for _ in range(min(top_k, len(candidate_embeddings))):
        best_idx = -1
        best_score = -float("inf")

        for idx in remaining:
            rel_score = relevance[idx]

            # Max similarity to any already selected
            if selected:
                max_sim = max(
                    _cosine_similarity(candidate_embeddings[idx], candidate_embeddings[s])
                    for s in selected
                )
            else:
                max_sim = 0.0

            mmr_score = lambda_mult * rel_score - (1 - lambda_mult) * max_sim

            if mmr_score > best_score:
                best_score = mmr_score
                best_idx = idx

        if best_idx >= 0:
            selected.append(best_idx)
            remaining.remove(best_idx)

    return selected
