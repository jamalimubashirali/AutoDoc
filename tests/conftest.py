"""Shared test fixtures."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from autodoc.utils.queue import EventQueue


# Reset the singleton queue before each test
@pytest.fixture(autouse=True)
def _reset_queue():
    EventQueue.reset()
    yield
    EventQueue.reset()


@pytest.fixture
def webhook_secret() -> str:
    return "test-secret-key-12345"


@pytest.fixture
def app(webhook_secret: str, monkeypatch):
    """Create a fresh FastAPI app with test settings."""
    from autodoc.config import settings
    monkeypatch.setattr(settings, "github_webhook_secret", webhook_secret)
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", webhook_secret)

    from autodoc.main import app
    return app


from httpx import AsyncClient, ASGITransport

@pytest.fixture
def client(app) -> TestClient:
    """Synchronous TestClient."""
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

@pytest.fixture
async def async_client(app) -> AsyncClient:
    """Asynchronous client for testing ASGI apps."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


def make_push_payload(
    repo: str = "owner/test-repo",
    branch: str = "main",
    sha: str = "abc1234567890def",
    files_modified: list[str] | None = None,
) -> dict:
    """Build a minimal valid GitHub push event payload."""
    return {
        "ref": f"refs/heads/{branch}",
        "before": "0" * 40,
        "after": sha,
        "repository": {
            "full_name": repo,
            "html_url": f"https://github.com/{repo}",
            "default_branch": "main",
        },
        "commits": [
            {
                "id": sha,
                "message": "test commit",
                "added": [],
                "removed": [],
                "modified": files_modified or ["README.md"],
            }
        ],
        "sender": {"login": "test-user"},
    }


def sign_payload(payload: bytes, secret: str) -> str:
    """Compute the HMAC-SHA256 signature for a payload."""
    digest = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload,
        digestmod=hashlib.sha256,
    ).hexdigest()
    return f"sha256={digest}"
