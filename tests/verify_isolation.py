import asyncio
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from autodoc.rag.store import VectorStore
from autodoc.config import settings

async def test_persistence_and_isolation():
    print(f"Configured Chroma path: {settings.chroma_storage_path}")
    
    # Create two different stores
    repo1 = "user/repo1"
    coll1 = repo1.replace("/", "_")
    store1 = VectorStore(collection_name=coll1)
    
    repo2 = "user/repo2"
    coll2 = repo2.replace("/", "_")
    store2 = VectorStore(collection_name=coll2)
    
    print(f"Store 1 count: {store1.count}")
    print(f"Store 2 count: {store2.count}")
    
    # Reset both for clean test (caution: this deletes data in these collections)
    store1.reset()
    store2.reset()
    
    # Add a dummy doc to store 1
    # Mocking chunk
    from autodoc.rag.chunker import DocChunk
    chunk = DocChunk(content="Hello Repo 1", metadata={"file_path": "test.txt", "chunk_index": 0})
    store1.add_documents([chunk], [[0.1] * 1536]) # Dummy embedding size
    
    print(f"After add - Store 1 count: {store1.count}")
    print(f"After add - Store 2 count: {store2.count}")
    
    assert store1.count == 1
    assert store2.count == 0
    print("Isolation test PASSED!")

if __name__ == "__main__":
    asyncio.run(test_persistence_and_isolation())
