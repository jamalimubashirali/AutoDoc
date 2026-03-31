"""Integration tests for the webhook endpoint."""

from __future__ import annotations

import json

from tests.conftest import make_push_payload, sign_payload


import pytest

class TestWebhookEndpoint:
    """Tests for POST /webhook."""

    @pytest.mark.asyncio
    async def test_push_event_accepted(self, async_client, webhook_secret):
        """Valid push event with correct HMAC returns 202."""
        payload = make_push_payload()
        body = json.dumps(payload).encode()
        sig = sign_payload(body, webhook_secret)

        response = await async_client.post(
            "/webhook",
            content=body,
            headers={
                "X-Hub-Signature-256": sig,
                "X-GitHub-Event": "push",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 202
        data = response.json()
        assert data["status"] == "accepted"
        assert data["commit"] == "abc1234"  # first 7 chars
        assert data["repo"] == "owner/test-repo"

    @pytest.mark.asyncio
    async def test_ping_event_returns_pong(self, async_client, webhook_secret):
        """GitHub ping event should return 200 with pong."""
        body = b'{"zen": "Keep it simple"}'
        sig = sign_payload(body, webhook_secret)

        response = await async_client.post(
            "/webhook",
            content=body,
            headers={
                "X-Hub-Signature-256": sig,
                "X-GitHub-Event": "ping",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 202  # FastAPI returns the route's status_code
        assert response.json()["status"] == "pong"

    @pytest.mark.asyncio
    async def test_invalid_hmac_returns_401(self, async_client):
        """Bad signature should get 401."""
        payload = make_push_payload()
        body = json.dumps(payload).encode()

        response = await async_client.post(
            "/webhook",
            content=body,
            headers={
                "X-Hub-Signature-256": "sha256=invalid",
                "X-GitHub-Event": "push",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_missing_signature_returns_401(self, async_client):
        """No signature header should get 401."""
        payload = make_push_payload()
        body = json.dumps(payload).encode()

        response = await async_client.post(
            "/webhook",
            content=body,
            headers={
                "X-GitHub-Event": "push",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_non_push_event_ignored(self, async_client, webhook_secret):
        """Non-push events (e.g., issues) should return status=ignored."""
        body = b'{"action": "opened"}'
        sig = sign_payload(body, webhook_secret)

        response = await async_client.post(
            "/webhook",
            content=body,
            headers={
                "X-Hub-Signature-256": sig,
                "X-GitHub-Event": "issues",
                "Content-Type": "application/json",
            },
        )

        assert response.status_code == 202
        assert response.json()["status"] == "ignored"

    @pytest.mark.asyncio
    async def test_health_endpoint(self, async_client):
        """GET /health should return ok with version."""
        response = await async_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data
