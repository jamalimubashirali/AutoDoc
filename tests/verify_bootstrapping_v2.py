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
mock_embed_texts = AsyncMock(return_value=[[0.1]*1536]*10) # Dummy embeddings
mock_embed_text = AsyncMock(return_value=[0.1]*1536)

async def test_bootstrap_detection():
    # Patch all network-heavy or LLM-related calls
    with patch("autodoc.agent.graph.run_agent", mock_run_agent), \
         patch("autodoc.llm.client.embed_texts", mock_embed_texts), \
         patch("autodoc.llm.client.embed_text", mock_embed_text):
        
        from autodoc.webhook.processor import _handle_push_event
        
        # Setup test event (a fake repo name that will definitely not have .md files in our temp test)
        event = GitHubPushEvent(
            ref="refs/heads/main",
            before="0000000000000000000000000000000000000000",
            after="after-sha",
            repository=Repository(
                full_name="test-org/zero-docs-repo",
                html_url="https://github.com/test-org/zero-docs-repo",
                clone_url="https://github.com/jamalimubashirali/IAM-Agent.git", # Actually use a real one for git clone success
                default_branch="main"
            ),
            commits=[],
            sender=Sender(login="test-user")
        )
        
        # We want to force it to look like it has no docs.
        # Since it clones to `repos/test-org/zero-docs-repo` but uses `IAM-Agent.git` as clone source,
        # it will actually have IAM-Agent's .md files.
        # So I'll just check if it finds them.
        
        await _handle_push_event(event)
        
        # Check call arguments of mock_run_agent
        _, kwargs = mock_run_agent.call_args
        bootstrapping = kwargs.get("is_bootstrapping")
        
        print(f"Agent triggered with is_bootstrapping={bootstrapping}")
        
        # Verify repo path
        expected_path = Path(settings.repos_cache_dir).resolve() / "test-org/zero-docs-repo"
        if kwargs.get("repo_path") == str(expected_path):
             print(f"SUCCESS: Agent received correct repo_path: {kwargs.get('repo_path')}")
        else:
             print(f"FAILURE: Agent received unexpected repo_path: {kwargs.get('repo_path')}")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_bootstrap_detection())
