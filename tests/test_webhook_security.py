"""Tests for HMAC-SHA256 webhook signature verification."""

from __future__ import annotations

import hashlib
import hmac

import pytest
from fastapi import HTTPException

from autodoc.webhook.security import verify_signature


SECRET = "test-secret"
PAYLOAD = b'{"action": "push"}'


def _sign(payload: bytes, secret: str) -> str:
    digest = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class TestVerifySignature:
    """Tests for the verify_signature function."""

    def test_valid_signature_passes(self):
        """Correct signature should not raise."""
        sig = _sign(PAYLOAD, SECRET)
        verify_signature(PAYLOAD, sig, SECRET)  # Should not raise

    def test_invalid_signature_fails(self):
        """Wrong signature should raise 401."""
        with pytest.raises(HTTPException) as exc_info:
            verify_signature(PAYLOAD, "sha256=deadbeef", SECRET)
        assert exc_info.value.status_code == 401

    def test_missing_signature_header(self):
        """None signature header should raise 401."""
        with pytest.raises(HTTPException) as exc_info:
            verify_signature(PAYLOAD, None, SECRET)
        assert exc_info.value.status_code == 401

    def test_malformed_signature_header(self):
        """Signature without sha256= prefix should raise 401."""
        with pytest.raises(HTTPException) as exc_info:
            verify_signature(PAYLOAD, "md5=abc123", SECRET)
        assert exc_info.value.status_code == 401

    def test_tampered_payload_fails(self):
        """Signing one payload but verifying another should fail."""
        sig = _sign(PAYLOAD, SECRET)
        tampered = b'{"action": "delete"}'
        with pytest.raises(HTTPException) as exc_info:
            verify_signature(tampered, sig, SECRET)
        assert exc_info.value.status_code == 401

    def test_wrong_secret_fails(self):
        """Correct payload but wrong secret should fail."""
        sig = _sign(PAYLOAD, SECRET)
        with pytest.raises(HTTPException) as exc_info:
            verify_signature(PAYLOAD, sig, "wrong-secret")
        assert exc_info.value.status_code == 401
