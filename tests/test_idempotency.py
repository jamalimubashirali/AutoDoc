"""Tests for IdempotencyGuard."""

import pytest
from autodoc.utils.idempotency import IdempotencyGuard


class TestIdempotencyGuard:
    def test_not_duplicate_on_first_see(self):
        guard = IdempotencyGuard()
        assert not guard.is_duplicate("owner/repo", "abc123")

    def test_duplicate_after_marking(self):
        guard = IdempotencyGuard()
        guard.mark_processed("owner/repo", "abc123")
        assert guard.is_duplicate("owner/repo", "abc123")

    def test_different_sha_not_duplicate(self):
        guard = IdempotencyGuard()
        guard.mark_processed("owner/repo", "abc123")
        assert not guard.is_duplicate("owner/repo", "def456")

    def test_different_repo_not_duplicate(self):
        guard = IdempotencyGuard()
        guard.mark_processed("owner/repo1", "abc123")
        assert not guard.is_duplicate("owner/repo2", "abc123")

    def test_lru_eviction(self):
        guard = IdempotencyGuard(max_size=3)
        guard.mark_processed("r", "sha1")
        guard.mark_processed("r", "sha2")
        guard.mark_processed("r", "sha3")
        guard.mark_processed("r", "sha4")  # evicts sha1

        assert not guard.is_duplicate("r", "sha1")  # evicted
        assert guard.is_duplicate("r", "sha4")       # still there

    def test_size_property(self):
        guard = IdempotencyGuard()
        assert guard.size == 0
        guard.mark_processed("r", "s1")
        assert guard.size == 1

    def test_clear(self):
        guard = IdempotencyGuard()
        guard.mark_processed("r", "s1")
        guard.clear()
        assert guard.size == 0
        assert not guard.is_duplicate("r", "s1")
