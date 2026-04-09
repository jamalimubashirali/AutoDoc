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
mock_embed_texts = AsyncMock(return_value=[[0.1]*1536]) # Dummy embedding
mock_embed_text = AsyncMock(return_value=[0.1]*1536)

async def test_bootstrap():
    # Patch all network-heavy or LLM-related calls
    with patch("autodoc.agent.graph.run_agent", mock_run_agent), \
         patch("autodoc.llm.client.embed_texts", mock_embed_texts), \
         patch("autodoc.llm.client.embed_text", mock_embed_text):
        
        from autodoc.webhook.processor import _handle_push_event
        
        # Setup test event
        event = GitHubPushEvent(
            ref="refs/heads/main",
            before="0000000000000000000000000000000000000000",
            after="70292783cacdd05023008cd30eaee0d8b1e1fdae",
            repository=Repository(
                full_name="jamalimubashirali/IAM-Agent",
                html_url="https://github.com/jamalimubashirali/IAM-Agent",
                clone_url="https://github.com/jamalimubashirali/IAM-Agent.git",
                default_branch="main"
            ),
            commits=[],
            sender=Sender(login="test-user")
        )
        
        print(f"Testing bootstrapping flow for {event.repository.full_name}...")
        await _handle_push_event(event)

if __name__ == "__main__":
    # Ensure cache dir exists
    Path(settings.repos_cache_dir).mkdir(exist_ok=True)
    
    logging.basicConfig(level=logging.INFO)
    asyncio.run(test_bootstrap())
    
    # Verify directory exists
    repo_path = Path(settings.repos_cache_dir) / "jamalimubashirali/IAM-Agent"
    if repo_path.exists():
        print(f"SUCCESS: Repository cloned to {repo_path}")
        # Check for docs
        md_files = list(repo_path.rglob("*.md"))
        print(f"Found {len(md_files)} .md files in repo.")
    else:
        print("FAILURE: Repository was not cloned.")
