"""Recursive character text splitter for document chunking.

Splits documents into overlapping chunks suitable for embedding and
vector-store indexing.  Uses a cascading split strategy:
``\\n\\n → \\n → . → <space>`` to preserve semantic boundaries.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# Split hierarchy — try the most meaningful separator first
SEPARATORS = ["\n\n", "\n", ". ", " "]


@dataclass
class DocChunk:
    """A chunk of document text with metadata."""

    content: str
    metadata: dict = field(default_factory=dict)

    @property
    def file_path(self) -> str:
        return self.metadata.get("file_path", "")

    @property
    def chunk_index(self) -> int:
        return self.metadata.get("chunk_index", 0)


def chunk_document(
    text: str,
    file_path: str = "",
    *,
    chunk_size: int = 512,
    overlap: int = 64,
    language: str = "",
) -> list[DocChunk]:
    """Split a document into overlapping chunks.

    Parameters
    ----------
    text : str
        Full document text.
    file_path : str
        Source file path (stored in metadata).
    chunk_size : int
        Target maximum characters per chunk.
    overlap : int
        Number of characters to overlap between consecutive chunks.
    language : str
        Programming language or doc format (stored in metadata).

    Returns
    -------
    list[DocChunk]
        Ordered list of chunks with metadata.
    """
    if not text.strip():
        return []

    pieces = _recursive_split(text, chunk_size, separators=list(SEPARATORS))

    # Merge small pieces + apply overlap
    chunks: list[DocChunk] = []
    current = ""

    for piece in pieces:
        # If adding this piece stays under chunk_size, accumulate
        if len(current) + len(piece) <= chunk_size:
            current += piece
        else:
            if current.strip():
                chunks.append(_make_chunk(current.strip(), file_path, len(chunks), language))
            # Start new chunk with overlap from tail of previous
            if overlap > 0 and current:
                tail = current[-overlap:]
                current = tail + piece
            else:
                current = piece

    # Flush remainder
    if current.strip():
        chunks.append(_make_chunk(current.strip(), file_path, len(chunks), language))

    logger.debug("Chunked %s into %d chunks (size=%d, overlap=%d)", file_path, len(chunks), chunk_size, overlap)
    return chunks


def _recursive_split(text: str, chunk_size: int, separators: list[str]) -> list[str]:
    """Recursively split text using the separator hierarchy."""
    if not separators or len(text) <= chunk_size:
        return [text]

    sep = separators[0]
    remaining_seps = separators[1:]

    parts = text.split(sep)
    result: list[str] = []

    for i, part in enumerate(parts):
        # Re-attach separator to preserve formatting (except for last piece)
        piece = part + sep if i < len(parts) - 1 else part

        if len(piece) <= chunk_size:
            result.append(piece)
        else:
            # Piece is still too large — split with finer separator
            result.extend(_recursive_split(piece, chunk_size, remaining_seps))

    return result


def _make_chunk(content: str, file_path: str, index: int, language: str) -> DocChunk:
    return DocChunk(
        content=content,
        metadata={
            "file_path": file_path,
            "chunk_index": index,
            "language": language,
            "char_count": len(content),
        },
    )
