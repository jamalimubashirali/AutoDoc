import asyncio
from unittest.mock import MagicMock, patch
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from autodoc.llm.client import chat_completion

async def test_refactored_fallback():
    # Mock OpenRouter (ChatOpenAI) to FAIL twice
    # Model loop tries twice
    # Then Native Google succeeds
    
    match_or_count = 0
    match_google = False

    async def mock_or_invoke(*args, **kwargs):
        nonlocal match_or_count
        match_or_count += 1
        return MagicMock(content="") # Empty response triggers retry or next model

    async def mock_google_invoke(*args, **kwargs):
        nonlocal match_google
        match_google = True
        return MagicMock(content="Final Fallback Success")

    with patch("langchain_openai.ChatOpenAI.ainvoke", side_effect=mock_or_invoke):
        with patch("langchain_google_genai.ChatGoogleGenerativeAI.ainvoke", side_effect=mock_google_invoke):
            from autodoc.config import settings
            settings.google_api_key = "test-key"
            settings.chat_model = "primary"
            settings.fallback_chat_model = "fallback" # This will be in models_to_try
            
            print("Starting refactored fallback test...")
            # We set retries=1 to speed up. 
            # Total attempts: 1 (primary) + 1 (secondary OR) + 1 (Native Google)
            result = await chat_completion([{"role": "user", "content": "hi"}], retries=1)
            print(f"Result: {result}")
            
            assert result == "Final Fallback Success"
            assert match_or_count == 2 # tries 'primary' then 'fallback' via OR
            assert match_google is True
            print("Refactored fallback test PASSED!")

if __name__ == "__main__":
    import logging
    # logging.basicConfig(level=logging.INFO)
    asyncio.run(test_refactored_fallback())
