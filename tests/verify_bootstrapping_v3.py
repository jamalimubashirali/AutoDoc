import asyncio
import logging
import sys
from unittest.mock import AsyncMock, patch, MagicMock
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from autodoc.webhook.models import GitHubPushEvent, Repository, Sender
from autodoc.config import settings

# Mock 1: Agent Graph
mock_run_agent = AsyncMock(return_value={"status": "mocked"})

# Mock 2: Embeddings
mock_embed_texts = AsyncMock(return_value=[[0.1]*1536]*10)
mock_embed_text = AsyncMock(return_value=[0.1]*1536)

async def test_bootstrap_detection_true():
    # Patch all network-heavy or LLM-related calls
    # AND patch rglob to return empty list (simulating zero docs)
    with patch("autodoc.agent.graph.run_agent", mock_run_agent), \
         patch("autodoc.llm.client.embed_texts", mock_embed_texts), \
         patch("autodoc.llm.client.embed_text", mock_embed_text), \
         patch("pathlib.Path.rglob", return_value=[]):
        
        from autodoc.webhook.processor import _handle_push_event
        
        event = GitHubPushEvent(
            ref="refs/heads/main",
            before="0000000000000000000000000000000000000000",
            after="after-sha",
            repository=Repository(
                full_name="test-org/zero-docs-repo",
                html_url="https://github.com/test-org/zero-docs-repo",
                clone_url="https://github.com/jamalimubashirali/IAM-Agent.git",
                default_branch="main"
            ),
            commits=[],
            sender=Sender(login="test-user")
        )
        
        await _handle_push_event(event)
        
        # Check call arguments
        _, kwargs = mock_run_agent.call_args
        bootstrapping = kwargs.get("is_bootstrapping")
        
        if bootstrapping is True:
             print("SUCCESS: Agent triggered with is_bootstrapping=True")
        else:
             print(f"FAILURE: Agent triggered with is_bootstrapping={bootstrapping}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_bootstrap_detection_true())
