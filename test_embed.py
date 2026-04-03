import asyncio
import logging
import os
import sys

# Add src to sys.path
sys.path.append(os.path.join(os.getcwd(), "src"))

from autodoc.llm.client import embed_texts
from autodoc.config import settings

logging.basicConfig(level=logging.INFO)

async def test_embeddings():
    print(f"Testing embeddings with model: {settings.embedding_model}")
    print(f"Base URL: {settings.openrouter_base_url}")
    
    texts = ["Hello world", "This is a test of the embedding system."]
    try:
        embeddings = await embed_texts(texts)
        print(f"Successfully retrieved {len(embeddings)} embeddings.")
        for i, emb in enumerate(embeddings):
            print(f"Embedding {i} length: {len(emb)}")
            print(f"First 5 values: {emb[:5]}")
    except Exception as e:
        print(f"Embedding failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_embeddings())
