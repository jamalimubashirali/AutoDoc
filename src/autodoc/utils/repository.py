"""Utility for managing local repository clones."""

import asyncio
import logging
from pathlib import Path
from autodoc.config import settings

logger = logging.getLogger(__name__)

async def ensure_local_repo(repo_full_name: str, clone_url: str) -> Path:
    """Ensure the repository is cloned and up to date in the cache directory.
    
    Parameters
    ----------
    repo_full_name : 
        Repository in 'owner/repo' format.
    clone_url : 
        HTTPS clone URL.

    Returns
    -------
    Path
        Path to the local repository root.
    """
    cache_root = Path(settings.repos_cache_dir)
    repo_path = cache_root / repo_full_name
    
    # 1. Update existing repo
    if (repo_path / ".git").exists():
        logger.info("Repo %s exists, pulling latest changes…", repo_full_name)
        process = await asyncio.create_subprocess_exec(
            "git", "pull",
            cwd=str(repo_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            logger.error("Git pull failed: %s", stderr.decode())
            # Non-fatal: proceed with what we have
    
    # 2. Clone new repo
    else:
        logger.info("Repo %s not found, cloning to %s …", repo_full_name, repo_path)
        repo_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Inject token into URL if available for authentication on private repos
        auth_url = clone_url
        if settings.github_token and "https://" in clone_url:
            auth_url = clone_url.replace("https://", f"https://{settings.github_token}@")

        process = await asyncio.create_subprocess_exec(
            "git", "clone", auth_url, str(repo_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            logger.error("Git clone failed: %s", stderr.decode())
            raise RuntimeError(f"Failed to clone repository {repo_full_name}")

    return repo_path.resolve()
