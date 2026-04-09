import asyncio
from unittest.mock import MagicMock, patch
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from autodoc.llm.client import chat_completion

async def test_native_fallback():
    # Mock OpenRouter (ChatOpenAI) to fail completely for all 3 primary attempts
    # Mock Native Google (ChatGoogleGenerativeAI) to succeed
    
    mock_or_resp = MagicMock(content="") # OpenRouter returns empty
    
    # We need to mock ChatOpenAI.ainvoke and ChatGoogleGenerativeAI.ainvoke
    
    match_or = False
    match_google = False

    async def mock_or_invoke(*args, **kwargs):
        nonlocal match_or
        match_or = True
        return MagicMock(content="")

    async def mock_google_invoke(*args, **kwargs):
        nonlocal match_google
        match_google = True
        return MagicMock(content="Native Google Success")

    with patch("langchain_openai.ChatOpenAI.ainvoke", side_effect=mock_or_invoke):
        with patch("langchain_google_genai.ChatGoogleGenerativeAI.ainvoke", side_effect=mock_google_invoke):
            print("Starting native fallback test...")
            # We must ensure google_api_key is set in settings for the test
            from autodoc.config import settings
            settings.google_api_key = "test-key"
            
            result = await chat_completion([{"role": "user", "content": "hi"}], retries=1)
            print(f"Result: {result}")
            
            assert result == "Native Google Success"
            assert match_or is True
            assert match_google is True
            print("Native fallback test PASSED!")

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_native_fallback())
