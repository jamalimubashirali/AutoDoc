import asyncio
from unittest.mock import MagicMock, patch
import sys
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from autodoc.llm.client import chat_completion

async def test_fallback_logic():
    # Setup mock for ChatOpenAI invoke
    # First 3 attempts (primary model) return empty
    # Next 1 attempt (fallback model) returns success
    
    mock_responses = [
        MagicMock(content=""), # Att 1 primary
        MagicMock(content=""), # Att 2 primary
        MagicMock(content=""), # Att 3 primary
        MagicMock(content="Fallback Success") # Att 1 fallback
    ]
    
    call_count = 0
    
    async def mock_ainvoke(*args, **kwargs):
        nonlocal call_count
        resp = mock_responses[call_count]
        call_count += 1
        return resp

    with patch("langchain_openai.ChatOpenAI.ainvoke", side_effect=mock_ainvoke):
        print("Starting fallback test...")
        result = await chat_completion([{"role": "user", "content": "hi"}], retries=3)
        print(f"Result: {result}")
        assert result == "Fallback Success"
        assert call_count == 4 # 3 failed primary + 1 successful fallback
        print("Fallback test PASSED!")

if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_fallback_logic())
