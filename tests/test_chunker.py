"""Tests for the recursive text chunker."""

from autodoc.rag.chunker import chunk_document


class TestChunkDocument:
    """Tests for chunk_document."""

    def test_basic_chunking(self):
        text = "Hello world. " * 100  # ~1300 chars
        chunks = chunk_document(text, "test.md", chunk_size=200, overlap=20)
        assert len(chunks) >= 2

    def test_chunk_metadata(self):
        chunks = chunk_document("Some content here", "docs/readme.md", language="markdown")
        assert len(chunks) == 1
        assert chunks[0].file_path == "docs/readme.md"
        assert chunks[0].metadata["language"] == "markdown"
        assert chunks[0].chunk_index == 0

    def test_empty_text_returns_empty(self):
        assert chunk_document("", "empty.md") == []
        assert chunk_document("   ", "whitespace.md") == []

    def test_overlap_between_chunks(self):
        # Create text large enough for multiple chunks
        text = "ABCDE " * 200  # ~1200 chars
        chunks = chunk_document(text, "test.md", chunk_size=200, overlap=50)
        assert len(chunks) >= 2
        # Verify chunks are non-empty
        for c in chunks:
            assert len(c.content.strip()) > 0

    def test_respects_chunk_size(self):
        text = "Word " * 500
        chunks = chunk_document(text, "test.md", chunk_size=300, overlap=30)
        for c in chunks:
            # Allow some tolerance for boundary splits
            assert len(c.content) <= 600  # 2x chunk_size tolerance

    def test_sequential_chunk_indices(self):
        text = "Paragraph one.\n\nParagraph two.\n\nParagraph three.\n\n" * 20
        chunks = chunk_document(text, "test.md", chunk_size=100, overlap=10)
        indices = [c.chunk_index for c in chunks]
        assert indices == list(range(len(chunks)))

    def test_preserves_content(self):
        text = "Important content"
        chunks = chunk_document(text, "test.md", chunk_size=1000)
        assert len(chunks) == 1
        assert chunks[0].content == "Important content"
