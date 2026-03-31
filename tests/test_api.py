"""Tests for the dashboard API endpoints."""

from __future__ import annotations

from unittest.mock import patch
import pytest
from httpx import AsyncClient, ASGITransport

from autodoc.main import app


@pytest.fixture
def mock_audit_entries():
    return [
        {
            "repo": "owner/repo",
            "sha": "123",
            "change_type": "bugfix",
            "rewrites_count": 1,
            "avg_confidence": 0.9,
            "confidence_scores": [0.9],
            "pr_url": "url1",
            "pr_number": 1,
            "auto_merged": True,
        },
        {
            "repo": "owner/repo",
            "sha": "456",
            "change_type": "feature",
            "rewrites_count": 0,
            "avg_confidence": 0.0,
            "confidence_scores": [],
            "error": "Failed",
        },
    ]


@pytest.mark.asyncio
async def test_health_check():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.asyncio
async def test_get_audit_logs(mock_audit_entries):
    with patch("autodoc.api.router.audit_logger.read_entries", return_value=mock_audit_entries) as mock_read:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/audit?limit=5")
            
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 2
        assert data[0]["sha"] == "123"
        mock_read.assert_called_once_with(limit=5)


@pytest.mark.asyncio
async def test_get_stats(mock_audit_entries):
    with patch("autodoc.api.router.audit_logger.read_entries", return_value=mock_audit_entries):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/stats")

        assert response.status_code == 200
        stats = response.json()
        assert stats["total_events"] == 2
        assert stats["total_prs"] == 1
        assert stats["auto_merge_rate"] == 100.0  # 1/1
        assert stats["avg_confidence"] == 0.9   # Only one entry has confidence > 0
        assert stats["health_score"] == 90      # 100 - (1 error * 10)


@pytest.mark.asyncio
async def test_get_stats_empty():
    with patch("autodoc.api.router.audit_logger.read_entries", return_value=[]):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            response = await ac.get("/api/stats")

        assert response.status_code == 200
        stats = response.json()
        assert stats["total_events"] == 0
        assert stats["total_prs"] == 0
        assert stats["auto_merge_rate"] == 0.0
        assert stats["avg_confidence"] == 0.0
        assert stats["health_score"] == 100
