"""HMAC-SHA256 webhook signature verification.

GitHub signs every webhook payload with the shared secret configured on the
repository.  The signature is sent in the ``X-Hub-Signature-256`` header as
``sha256=<hex-digest>``.

Security notes
--------------
* We use ``hmac.compare_digest`` — a constant-time comparison that prevents
  timing side-channel attacks.
* The raw request body (bytes) must be used for HMAC verification — **never**
  the re-serialised JSON — because whitespace / key ordering differences would
  break the digest.
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)


def verify_signature(payload_body: bytes, signature_header: str | None, secret: str) -> None:
    """Verify the HMAC-SHA256 signature of a webhook payload.

    Parameters
    ----------
    payload_body:
        Raw bytes of the request body exactly as received.
    signature_header:
        Value of the ``X-Hub-Signature-256`` header (e.g. ``sha256=abc123…``).
    secret:
        The shared webhook secret configured in GitHub and the server.

    Raises
    ------
    HTTPException(401)
        If the header is missing, malformed, or the digest does not match.
    """
    if not signature_header:
        logger.warning("Webhook received without X-Hub-Signature-256 header")
        raise HTTPException(status_code=401, detail="Missing signature header")

    # GitHub sends: sha256=<hex digest>
    if not signature_header.startswith("sha256="):
        logger.warning("Malformed signature header: %s", signature_header)
        raise HTTPException(status_code=401, detail="Malformed signature header")

    expected_signature = signature_header.removeprefix("sha256=")

    computed_digest = hmac.new(
        key=secret.encode("utf-8"),
        msg=payload_body,
        digestmod=hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(computed_digest, expected_signature):
        logger.warning("HMAC signature mismatch — rejecting webhook")
        raise HTTPException(status_code=401, detail="Invalid signature")

    logger.debug("HMAC signature verified successfully")


async def get_verified_body(request: Request, secret: str) -> bytes:
    """FastAPI dependency — read raw body, verify signature, return body bytes.

    This must read the body *before* FastAPI parses JSON so the raw bytes
    match what GitHub signed.
    """
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")
    verify_signature(body, signature, secret)
    return body
