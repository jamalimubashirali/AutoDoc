"""Tests for AuditLogger."""

import json
import pytest
from pathlib import Path

from autodoc.utils.audit import AuditLogger


@pytest.fixture
def audit_file(tmp_path):
    return tmp_path / "test_audit.jsonl"


class TestAuditLogger:
    def test_creates_log_entry(self, audit_file):
        logger = AuditLogger(path=audit_file)
        entry = logger.log(
            repo="owner/repo",
            sha="abc1234567",
            change_type="bugfix",
            rewrites_count=2,
            confidence_scores=[0.85, 0.92],
            pr_url="https://github.com/owner/repo/pull/1",
            pr_number=1,
            auto_merged=True,
        )

        assert entry["repo"] == "owner/repo"
        assert entry["avg_confidence"] == 0.885
        assert "timestamp" in entry

    def test_appends_to_file(self, audit_file):
        logger = AuditLogger(path=audit_file)
        logger.log(repo="r1", sha="s1", change_type="a", rewrites_count=1, confidence_scores=[0.5])
        logger.log(repo="r2", sha="s2", change_type="b", rewrites_count=2, confidence_scores=[0.8])

        lines = audit_file.read_text().strip().split("\n")
        assert len(lines) == 2
        assert json.loads(lines[0])["repo"] == "r1"
        assert json.loads(lines[1])["repo"] == "r2"

    def test_read_entries(self, audit_file):
        logger = AuditLogger(path=audit_file)
        for i in range(5):
            logger.log(repo=f"r{i}", sha=f"s{i}", change_type="x", rewrites_count=0, confidence_scores=[])

        entries = logger.read_entries(limit=3)
        assert len(entries) == 3
        assert entries[0]["repo"] == "r2"  # last 3 of 0..4

    def test_empty_file_read_entries(self, audit_file):
        logger = AuditLogger(path=audit_file)
        assert logger.read_entries() == []

    def test_avg_confidence_zero_with_no_scores(self, audit_file):
        logger = AuditLogger(path=audit_file)
        entry = logger.log(repo="r", sha="s", change_type="x", rewrites_count=0, confidence_scores=[])
        assert entry["avg_confidence"] == 0.0

    def test_rotation(self, audit_file):
        logger = AuditLogger(path=audit_file, max_size=100)  # Very small limit
        # Write enough to exceed 100 bytes
        for i in range(20):
            logger.log(repo=f"repo{i}", sha=f"sha{i}", change_type="x", rewrites_count=0, confidence_scores=[0.5])

        # After rotation, a rotated file should exist
        rotated = list(audit_file.parent.glob("*.jsonl"))
        assert len(rotated) >= 2  # Original + at least one rotated

    def test_error_field_included(self, audit_file):
        logger = AuditLogger(path=audit_file)
        entry = logger.log(
            repo="r", sha="s", change_type="x", rewrites_count=0,
            confidence_scores=[], error="something failed"
        )
        assert entry["error"] == "something failed"
