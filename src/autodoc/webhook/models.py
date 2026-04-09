"""Pydantic models for GitHub webhook push event payloads.

Only the fields needed by AutoDoc are parsed — everything else is silently
ignored thanks to ``model_config["extra"] = "ignore"``.

Reference
---------
https://docs.github.com/en/webhooks/webhook-events-and-payloads#push
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class Repository(BaseModel):
    """GitHub repository metadata (subset)."""

    full_name: str = Field(..., description="owner/repo format")
    html_url: str = Field(..., description="Browser URL of the repository")
    clone_url: str = Field(..., description="HTTPS clone URL")
    default_branch: str = Field(default="main", description="Default branch name")

    model_config = {"extra": "ignore"}


class Commit(BaseModel):
    """A single commit within the push event."""

    id: str = Field(..., description="Full 40-char SHA")
    message: str = Field(default="", description="Commit message")
    added: list[str] = Field(default_factory=list, description="Files added")
    removed: list[str] = Field(default_factory=list, description="Files removed")
    modified: list[str] = Field(default_factory=list, description="Files modified")

    model_config = {"extra": "ignore"}

    @property
    def all_changed_files(self) -> list[str]:
        """Unique list of all files touched in this commit."""
        return list(set(self.added + self.removed + self.modified))


class Sender(BaseModel):
    """The user who triggered the push."""

    login: str = Field(..., description="GitHub username")

    model_config = {"extra": "ignore"}


class GitHubPushEvent(BaseModel):
    """Parsed push event from GitHub webhook.

    This is the top-level model that ``POST /webhook`` parses the request
    body into.
    """

    ref: str = Field(..., description="Full ref, e.g. refs/heads/main")
    before: str = Field(..., description="SHA before the push")
    after: str = Field(..., description="SHA after the push (head)")
    repository: Repository
    commits: list[Commit] = Field(default_factory=list)
    sender: Sender

    model_config = {"extra": "ignore"}

    @property
    def branch(self) -> str:
        """Extract branch name from ref (e.g. 'refs/heads/main' → 'main')."""
        return self.ref.removeprefix("refs/heads/")

    @property
    def short_sha(self) -> str:
        """First 7 chars of the head commit SHA."""
        return self.after[:7]

    @property
    def all_changed_files(self) -> list[str]:
        """Aggregate unique changed files across all commits in the push."""
        files: set[str] = set()
        for commit in self.commits:
            files.update(commit.all_changed_files)
        return sorted(files)
