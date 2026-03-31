"""GitHub PR writer — creates documentation update pull requests.

Handles the full flow: create branch → commit file changes → open PR →
optionally auto-merge based on confidence score.
"""

from __future__ import annotations

import base64
import logging
from typing import Any, TypedDict

import httpx

from autodoc.agent.judge import ScoredRewrite

logger = logging.getLogger(__name__)

_GITHUB_API = "https://api.github.com"


class PrResult(TypedDict):
    """Result of a PR creation attempt."""

    pr_url: str
    pr_number: int
    branch_name: str
    auto_merged: bool
    files_changed: int


def _headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


async def _get_default_branch_sha(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    branch: str = "main",
) -> str:
    """Get the latest SHA of the default branch."""
    url = f"{_GITHUB_API}/repos/{repo}/git/ref/heads/{branch}"
    resp = await client.get(url, headers=_headers(token))
    resp.raise_for_status()
    return resp.json()["object"]["sha"]


async def _create_branch(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    branch_name: str,
    base_sha: str,
) -> None:
    """Create a new branch from the given SHA."""
    url = f"{_GITHUB_API}/repos/{repo}/git/refs"
    payload = {"ref": f"refs/heads/{branch_name}", "sha": base_sha}
    resp = await client.post(url, headers=_headers(token), json=payload)
    resp.raise_for_status()
    logger.info("Created branch %s on %s", branch_name, repo)


async def _get_file_content(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    path: str,
    branch: str,
) -> tuple[str, str]:
    """Get file content and SHA from a branch.

    Returns (content, file_sha). If file doesn't exist, returns ("", "").
    """
    url = f"{_GITHUB_API}/repos/{repo}/contents/{path}"
    params = {"ref": branch}
    resp = await client.get(url, headers=_headers(token), params=params)

    if resp.status_code == 404:
        return "", ""

    resp.raise_for_status()
    data = resp.json()
    content = base64.b64decode(data["content"]).decode("utf-8")
    return content, data["sha"]


async def _update_file(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    path: str,
    content: str,
    message: str,
    branch: str,
    file_sha: str = "",
) -> None:
    """Create or update a file on a branch via the Contents API."""
    url = f"{_GITHUB_API}/repos/{repo}/contents/{path}"
    payload: dict[str, Any] = {
        "message": message,
        "content": base64.b64encode(content.encode("utf-8")).decode("ascii"),
        "branch": branch,
    }
    if file_sha:
        payload["sha"] = file_sha

    resp = await client.put(url, headers=_headers(token), json=payload)
    resp.raise_for_status()
    logger.info("Updated %s on branch %s", path, branch)


async def _create_pull_request(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    title: str,
    body: str,
    head: str,
    base: str = "main",
) -> dict:
    """Open a pull request."""
    url = f"{_GITHUB_API}/repos/{repo}/pulls"
    payload = {
        "title": title,
        "body": body,
        "head": head,
        "base": base,
    }
    resp = await client.post(url, headers=_headers(token), json=payload)
    resp.raise_for_status()
    pr_data = resp.json()
    logger.info("Opened PR #%d: %s", pr_data["number"], title)
    return pr_data


async def _merge_pull_request(
    client: httpx.AsyncClient,
    repo: str,
    token: str,
    pr_number: int,
) -> bool:
    """Merge a pull request via the API."""
    url = f"{_GITHUB_API}/repos/{repo}/pulls/{pr_number}/merge"
    payload = {"merge_method": "squash"}
    resp = await client.put(url, headers=_headers(token), json=payload)

    if resp.status_code == 200:
        logger.info("Auto-merged PR #%d", pr_number)
        return True
    else:
        logger.warning(
            "Auto-merge failed for PR #%d: %s %s",
            pr_number,
            resp.status_code,
            resp.text[:200],
        )
        return False


async def create_documentation_pr(
    repo: str,
    rewrites: list[ScoredRewrite],
    token: str,
    head_sha: str,
    pr_title: str,
    pr_body: str,
    base_branch: str = "main",
    auto_merge_threshold: float = 0.85,
) -> PrResult:
    """Create a documentation PR with the given rewrites.

    Parameters
    ----------
    repo : str
        Repository full name (owner/repo).
    rewrites : list[ScoredRewrite]
        Scored rewrites to apply.
    token : str
        GitHub API token.
    head_sha : str
        Head commit SHA (used for branch naming).
    pr_title : str
        PR title.
    pr_body : str
        PR body markdown.
    base_branch : str
        Target branch for the PR.
    auto_merge_threshold : float
        If all rewrites score >= this, auto-merge.

    Returns
    -------
    PrResult
        Result with PR URL, number, and auto-merge status.
    """
    branch_name = f"autodoc/{head_sha[:7]}"

    async with httpx.AsyncClient(timeout=30.0) as client:
        # 1. Get base branch SHA and create new branch
        base_sha = await _get_default_branch_sha(client, repo, token, base_branch)
        await _create_branch(client, repo, token, branch_name, base_sha)

        # 2. Apply each rewrite as a commit
        files_changed = 0
        for rw in rewrites:
            file_path = rw["file_path"]

            # Get existing content
            existing_content, file_sha = await _get_file_content(
                client, repo, token, file_path, branch_name
            )

            # Apply the rewrite
            if rw["original"] and rw["original"] in existing_content:
                new_content = existing_content.replace(
                    rw["original"], rw["updated"], 1
                )
            elif not existing_content:
                # New file — write the updated content directly
                new_content = rw["updated"]
            else:
                # Can't find the original text — append to end
                new_content = existing_content + "\n\n" + rw["updated"]
                logger.warning(
                    "Could not find original text in %s — appending instead",
                    file_path,
                )

            await _update_file(
                client,
                repo,
                token,
                file_path,
                new_content,
                f"docs: update {rw['section']} in {file_path}",
                branch_name,
                file_sha,
            )
            files_changed += 1

        # 3. Open the PR
        pr_data = await _create_pull_request(
            client, repo, token, pr_title, pr_body, branch_name, base_branch
        )

        pr_url = pr_data["html_url"]
        pr_number = pr_data["number"]

        # 4. Auto-merge if confidence is high enough
        auto_merged = False
        if rewrites:
            all_confident = all(
                rw["confidence"] >= auto_merge_threshold for rw in rewrites
            )
            if all_confident:
                logger.info(
                    "All rewrites above threshold (%.2f) — auto-merging PR #%d",
                    auto_merge_threshold,
                    pr_number,
                )
                auto_merged = await _merge_pull_request(
                    client, repo, token, pr_number
                )

    return PrResult(
        pr_url=pr_url,
        pr_number=pr_number,
        branch_name=branch_name,
        auto_merged=auto_merged,
        files_changed=files_changed,
    )
