"""Tests for the ChromaDB vector store wrapper."""

import shutil
import tempfile

import pytest

from autodoc.rag.chunker import DocChunk
from autodoc.rag.store import VectorStore, _cosine_similarity


@pytest.fixture
def temp_dir():
    d = tempfile.mkdtemp()
    yield d
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def store(temp_dir):
    return VectorStore(
        collection_name="test_collection",
        persist_directory=temp_dir,
    )


def _make_chunks(n: int, file_path: str = "test.md") -> list[DocChunk]:
    return [
        DocChunk(
            content=f"Chunk {i} content about topic {i}",
            metadata={"file_path": file_path, "chunk_index": i, "language": "markdown"},
        )
        for i in range(n)
    ]


def _fake_embeddings(n: int, dim: int = 8) -> list[list[float]]:
    """Generate simple distinguishable fake embeddings."""
    embeds = []
    for i in range(n):
        vec = [0.0] * dim
        vec[i % dim] = 1.0  # one-hot-ish
        embeds.append(vec)
    return embeds


class TestVectorStore:
    """Tests for VectorStore."""

    def test_add_and_count(self, store):
        chunks = _make_chunks(3)
        embeds = _fake_embeddings(3)
        store.add_documents(chunks, embeds)
        assert store.count == 3

    def test_query_returns_results(self, store):
        chunks = _make_chunks(5)
        embeds = _fake_embeddings(5)
        store.add_documents(chunks, embeds)

        query_vec = [1.0] + [0.0] * 7  # Closest to chunk 0
        results = store.query(query_vec, top_k=2)
        assert len(results) == 2
        assert isinstance(results[0], DocChunk)

    def test_delete_by_file(self, store):
        chunks_a = _make_chunks(3, file_path="file_a.md")
        chunks_b = _make_chunks(2, file_path="file_b.md")
        embeds = _fake_embeddings(5)

        store.add_documents(chunks_a, embeds[:3])
        store.add_documents(chunks_b, embeds[3:])
        assert store.count == 5

        store.delete_by_file("file_a.md")
        assert store.count == 2

    def test_upsert_replaces_existing(self, store):
        chunks = _make_chunks(2)
        embeds = _fake_embeddings(2)
        store.add_documents(chunks, embeds)
        assert store.count == 2

        # Upsert same IDs with updated content
        chunks[0].content = "Updated content"
        store.add_documents(chunks, embeds)
        assert store.count == 2  # No duplicates

    def test_reset_clears_all(self, store):
        chunks = _make_chunks(3)
        embeds = _fake_embeddings(3)
        store.add_documents(chunks, embeds)
        assert store.count == 3

        store.reset()
        assert store.count == 0

    def test_query_mmr_returns_diverse_results(self, store):
        chunks = _make_chunks(6)
        embeds = _fake_embeddings(6)
        store.add_documents(chunks, embeds)

        query_vec = [1.0] + [0.0] * 7
        results = store.query_mmr(query_vec, top_k=3, fetch_k=6, lambda_mult=0.5)
        assert len(results) == 3

    def test_empty_store_query(self, store):
        query_vec = [1.0] * 8
        results = store.query(query_vec, top_k=5)
        assert results == []


class TestCosineSimilarity:
    """Tests for _cosine_similarity helper."""

    def test_identical_vectors(self):
        assert abs(_cosine_similarity([1, 0], [1, 0]) - 1.0) < 1e-6

    def test_orthogonal_vectors(self):
        assert abs(_cosine_similarity([1, 0], [0, 1])) < 1e-6

    def test_zero_vector(self):
        assert _cosine_similarity([0, 0], [1, 1]) == 0.0
