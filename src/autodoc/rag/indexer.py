"""Repository indexer — indexes source and doc files into the vector store.

Supports two modes:
* **Full index** — scan an entire local repo directory.
* **Delta index** — re-index only the files that changed in a push event.
"""

from __future__ import annotations

import logging
from pathlib import Path

from autodoc.llm.client import embed_texts
from autodoc.rag.chunker import DocChunk, chunk_document
from autodoc.rag.store import VectorStore

logger = logging.getLogger(__name__)

# File extensions to index
INDEXABLE_EXTENSIONS = {
    # Documentation
    ".md", ".rst", ".txt", ".adoc", ".mdx",
    # Source code
    ".py", ".js", ".ts", ".jsx", ".tsx",
    # Config / API specs
    ".yaml", ".yml", ".json", ".toml",
}

# Directories to skip
SKIP_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv",
    "dist", "build", ".tox", ".mypy_cache", ".pytest_cache",
    "chroma_data", ".egg-info",
}

# Max file size to index (500 KB)
MAX_FILE_SIZE = 500_000

# Embedding batch size
EMBED_BATCH_SIZE = 32


def _detect_language(file_path: str) -> str:
    """Detect language/format from file extension."""
    ext = Path(file_path).suffix.lower()
    lang_map = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".jsx": "jsx",
        ".tsx": "tsx",
        ".md": "markdown",
        ".rst": "restructuredtext",
        ".yaml": "yaml",
        ".yml": "yaml",
        ".json": "json",
        ".toml": "toml",
    }
    return lang_map.get(ext, "text")


def discover_files(repo_path: str) -> list[str]:
    """Discover all indexable files in a repository directory.

    Returns absolute paths of files matching ``INDEXABLE_EXTENSIONS``
    while skipping directories in ``SKIP_DIRS``.
    """
    root = Path(repo_path)
    files: list[str] = []

    for path in root.rglob("*"):
        # Skip excluded directories
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() not in INDEXABLE_EXTENSIONS:
            continue
        if path.stat().st_size > MAX_FILE_SIZE:
            logger.debug("Skipping large file: %s (%d bytes)", path, path.stat().st_size)
            continue
        files.append(str(path))

    logger.info("Discovered %d indexable files in %s", len(files), repo_path)
    return files


async def index_repository(
    repo_path: str,
    store: VectorStore,
    *,
    chunk_size: int = 512,
    overlap: int = 64,
) -> int:
    """Index an entire repository into the vector store.

    Parameters
    ----------
    repo_path :
        Path to the local repository root.
    store :
        VectorStore instance to write to.
    chunk_size, overlap :
        Chunking parameters.

    Returns
    -------
    int
        Total number of chunks indexed.
    """
    files = discover_files(repo_path)
    total_chunks = 0

    # Process files in batches
    all_chunks: list[DocChunk] = []

    for file_path in files:
        try:
            text = Path(file_path).read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            logger.warning("Failed to read %s: %s", file_path, exc)
            continue

        if not text.strip():
            continue

        # Make path relative for cleaner metadata
        rel_path = str(Path(file_path).relative_to(repo_path))
        language = _detect_language(file_path)

        chunks = chunk_document(
            text, rel_path, chunk_size=chunk_size, overlap=overlap, language=language
        )
        all_chunks.extend(chunks)

    # Batch embed and store
    if all_chunks:
        total_chunks = await _embed_and_store(all_chunks, store)

    logger.info("Full index complete — %d chunks from %d files", total_chunks, len(files))
    return total_chunks


async def delta_index(
    changed_files: list[str],
    repo_path: str,
    store: VectorStore,
    *,
    chunk_size: int = 512,
    overlap: int = 64,
) -> int:
    """Re-index only the files that changed.

    For each changed file:
    1. Delete existing chunks from the store.
    2. Re-read, re-chunk, re-embed, and re-insert.

    Parameters
    ----------
    changed_files :
        List of file paths (relative to repo root) that changed.
    repo_path :
        Path to the local repository root.
    store :
        VectorStore instance.

    Returns
    -------
    int
        Number of chunks re-indexed.
    """
    all_chunks: list[DocChunk] = []

    for rel_path in changed_files:
        # Delete old chunks for this file
        store.delete_by_file(rel_path)

        full_path = Path(repo_path) / rel_path
        if not full_path.exists():
            logger.info("File deleted, removed from index: %s", rel_path)
            continue

        if full_path.suffix.lower() not in INDEXABLE_EXTENSIONS:
            continue

        try:
            text = full_path.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            logger.warning("Failed to read %s: %s", rel_path, exc)
            continue

        if not text.strip():
            continue

        language = _detect_language(rel_path)
        chunks = chunk_document(
            text, rel_path, chunk_size=chunk_size, overlap=overlap, language=language
        )
        all_chunks.extend(chunks)

    total = 0
    if all_chunks:
        total = await _embed_and_store(all_chunks, store)

    logger.info("Delta index complete — %d chunks from %d files", total, len(changed_files))
    return total


async def _embed_and_store(chunks: list[DocChunk], store: VectorStore) -> int:
    """Embed chunks in batches and store them."""
    total = 0

    for i in range(0, len(chunks), EMBED_BATCH_SIZE):
        batch = chunks[i : i + EMBED_BATCH_SIZE]
        texts = [c.content for c in batch]

        try:
            embeddings = await embed_texts(texts)
            store.add_documents(batch, embeddings)
            total += len(batch)
        except Exception as exc:
            logger.error("Failed to embed/store batch %d: %s", i // EMBED_BATCH_SIZE, exc)

    return total
