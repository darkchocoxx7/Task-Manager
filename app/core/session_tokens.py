"""Opaque session-token generation, strict decoding, and hashing."""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
import secrets


SESSION_TOKEN_BYTES = 32
MAX_ENCODED_TOKEN_LENGTH = 128
_CANONICAL_BASE64URL = re.compile(r"^[A-Za-z0-9_-]+$")


class SessionTokenError(ValueError):
    """Raised when an encoded session token is malformed."""


def encode_token(raw_token: bytes) -> str:
    if not isinstance(raw_token, bytes) or len(raw_token) != SESSION_TOKEN_BYTES:
        raise SessionTokenError("Session token must contain exactly 32 raw bytes.")
    return base64.urlsafe_b64encode(raw_token).rstrip(b"=").decode("ascii")


def decode_token(encoded_token: object) -> bytes:
    if not isinstance(encoded_token, str) or not encoded_token or len(encoded_token) > MAX_ENCODED_TOKEN_LENGTH:
        raise SessionTokenError("Session token encoding is invalid.")
    if not _CANONICAL_BASE64URL.fullmatch(encoded_token) or len(encoded_token) % 4 == 1:
        raise SessionTokenError("Session token encoding is invalid.")
    try:
        decoded = base64.b64decode(encoded_token + "=" * (-len(encoded_token) % 4), altchars=b"-_", validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SessionTokenError("Session token encoding is invalid.") from exc
    if len(decoded) != SESSION_TOKEN_BYTES or encode_token(decoded) != encoded_token:
        raise SessionTokenError("Session token encoding is invalid.")
    return decoded


def generate_raw_session_token() -> bytes:
    raw_token = secrets.token_bytes(SESSION_TOKEN_BYTES)
    if len(raw_token) != SESSION_TOKEN_BYTES:  # defensive check for a bad provider
        raise RuntimeError("Secure random source returned an invalid session token length.")
    return raw_token


def generate_session_token() -> str:
    return encode_token(generate_raw_session_token())


def hash_raw_session_token(raw_token: bytes) -> bytes:
    if not isinstance(raw_token, bytes) or len(raw_token) != SESSION_TOKEN_BYTES:
        raise SessionTokenError("Session token must contain exactly 32 raw bytes.")
    return hashlib.sha256(raw_token).digest()


def hash_session_token(encoded_token: object) -> bytes:
    return hash_raw_session_token(decode_token(encoded_token))
