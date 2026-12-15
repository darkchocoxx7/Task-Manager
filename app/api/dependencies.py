"""Reusable authentication and trusted-origin dependencies."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import (
    AuthenticationConfigurationError,
    Settings,
    get_authentication_settings,
)
from app.core.csrf import verify_csrf_token
from app.core.errors import ApiError
from app.core.session_tokens import SessionTokenError, decode_token
from app.db.session import get_db_session
from app.services.auth import AuthenticatedSession, InvalidSessionError, load_authenticated_session


def _authentication_settings() -> Settings:
    try:
        return get_authentication_settings()
    except AuthenticationConfigurationError as exc:
        raise ApiError(500, "AUTH_CONFIGURATION_ERROR", "Authentication is not configured safely.") from exc


SessionDependency = Annotated[Session, Depends(get_db_session)]
AuthSettingsDependency = Annotated[Settings, Depends(_authentication_settings)]


def require_trusted_origin(request: Request, settings: Settings) -> None:
    origin = request.headers.get("origin")
    if not origin or origin == "null" or origin not in settings.trusted_frontend_origins:
        raise ApiError(403, "UNTRUSTED_ORIGIN", "Request origin is not trusted.")


def client_peer_key(request: Request) -> str:
    return request.client.host if request.client and request.client.host else "unknown-peer"


def _raw_session_cookie(request: Request, settings: Settings) -> bytes:
    encoded = request.cookies.get(settings.session_cookie_name)
    if not encoded:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Authentication is required.")
    try:
        return decode_token(encoded)
    except SessionTokenError as exc:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Authentication is required.") from exc


def current_session(
    request: Request,
    settings: AuthSettingsDependency,
    session: SessionDependency,
) -> AuthenticatedSession:
    raw_token = _raw_session_cookie(request, settings)
    try:
        return load_authenticated_session(session, settings, raw_token)
    except InvalidSessionError as exc:
        raise ApiError(401, "AUTHENTICATION_REQUIRED", "Authentication is required.") from exc


def optional_current_session(
    request: Request,
    settings: Settings,
    session: Session,
) -> AuthenticatedSession | None:
    encoded = request.cookies.get(settings.session_cookie_name)
    if not encoded:
        return None
    try:
        raw_token = decode_token(encoded)
    except SessionTokenError:
        return None
    try:
        return load_authenticated_session(session, settings, raw_token)
    except InvalidSessionError:
        return None


def require_csrf(
    request: Request,
    settings: AuthSettingsDependency,
    authenticated: Annotated[AuthenticatedSession, Depends(current_session)],
    csrf_token: Annotated[str | None, Header(alias="X-CSRF-Token")] = None,
) -> AuthenticatedSession:
    """Require a trusted browser origin and a valid session-bound CSRF token."""

    require_trusted_origin(request, settings)
    secret = settings.csrf_secret.get_secret_value()
    if not verify_csrf_token(authenticated.raw_token, csrf_token, secret):
        raise ApiError(403, "CSRF_INVALID", "CSRF validation failed.")
    return authenticated


CsrfProtectedSessionDependency = Annotated[
    AuthenticatedSession,
    Depends(require_csrf),
]
