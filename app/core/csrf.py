"""Deterministic session-bound HMAC-SHA256 CSRF token primitives."""

from __future__ import annotations

import base64
import hashlib
import hmac

from app.core.session_tokens import SESSION_TOKEN_BYTES, SessionTokenError, decode_token


CSRF_SECRET_MIN_BYTES = 32
CSRF_TOKEN_BYTES = hashlib.sha256().digest_size
_CSRF_CONTEXT = b"csrf:v1:"


class CsrfConfigurationError(ValueError):
    """Raised when the server-side CSRF secret is unsafe to use."""


def _secret_bytes(secret: object) -> bytes:
    if isinstance(secret, bytes):
        secret_bytes = secret
    elif isinstance(secret, str):
        secret_bytes = secret.encode("utf-8")
    else:
        raise CsrfConfigurationError("CSRF secret must be text or bytes.")
    if len(secret_bytes) < CSRF_SECRET_MIN_BYTES:
        raise CsrfConfigurationError("CSRF secret must contain at least 256 bits of secret material.")
    return secret_bytes


def _encode_digest(digest: bytes) -> str:
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def derive_csrf_token(raw_session_token: bytes, secret: object) -> str:
    if not isinstance(raw_session_token, bytes) or len(raw_session_token) != SESSION_TOKEN_BYTES:
        raise SessionTokenError("Session token must contain exactly 32 raw bytes.")
    digest = hmac.new(_secret_bytes(secret), _CSRF_CONTEXT + raw_session_token, hashlib.sha256).digest()
    return _encode_digest(digest)


def derive_csrf_token_from_session_token(encoded_session_token: object, secret: object) -> str:
    return derive_csrf_token(decode_token(encoded_session_token), secret)


def verify_csrf_token(raw_session_token: bytes, supplied_token: object, secret: object) -> bool:
    if not isinstance(supplied_token, str) or len(supplied_token) > 128:
        return False
    try:
        expected = derive_csrf_token(raw_session_token, secret)
    except (CsrfConfigurationError, SessionTokenError):
        return False
    return hmac.compare_digest(expected, supplied_token)
