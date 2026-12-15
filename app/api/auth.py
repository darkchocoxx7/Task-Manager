"""First-party authentication endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response, status

from app.api.dependencies import (
    AuthSettingsDependency,
    SessionDependency,
    client_peer_key,
    current_session,
    optional_current_session,
    require_trusted_origin,
)
from app.core.csrf import derive_csrf_token, verify_csrf_token
from app.core.errors import ApiError
from app.core.passwords import PasswordHashCapacityError, hash_password_async
from app.core.session_tokens import SessionTokenError, decode_token
from app.schemas.auth import (
    CsrfResponse,
    CurrentUserResponse,
    LoginRequest,
    LoginResponse,
    RegistrationRequest,
    RegistrationResponse,
)
from app.services import auth


router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
CsrfHeader = Annotated[str | None, Header(alias="X-CSRF-Token")]

REGISTRATION_MESSAGE = "Registration request processed. Email ownership has not been verified."


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def _rate_limit(decision: auth.RateLimitDecision) -> None:
    if not decision.allowed:
        raise auth.rate_limit_error(decision)


def _set_session_cookie(response: Response, settings, raw_token: bytes) -> None:
    from app.core.session_tokens import encode_token

    response.set_cookie(
        key=settings.session_cookie_name,
        value=encode_token(raw_token),
        max_age=settings.session_absolute_lifetime_seconds,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="lax",
        path="/",
    )


def _clear_session_cookie(response: Response, settings) -> None:
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


@router.post("/register", response_model=RegistrationResponse)
async def register(
    request: Request,
    response: Response,
    payload: RegistrationRequest,
    settings: AuthSettingsDependency,
    session: SessionDependency,
) -> RegistrationResponse:
    require_trusted_origin(request, settings)
    if not settings.allow_development_registration:
        raise ApiError(403, "REGISTRATION_DISABLED", "Registration is disabled.")

    limiter = auth.get_auth_rate_limiter()
    _rate_limit(
        limiter.admit_many(
            [(auth.registration_rate_policy(settings), f"client:{client_peer_key(request)}")]
        )
    )
    auth.cleanup_sessions(session, settings)
    try:
        password_hash = await hash_password_async(payload.password.get_secret_value())
    except PasswordHashCapacityError as exc:
        raise ApiError(
            429,
            "AUTH_WORK_LIMIT",
            "Authentication is busy. Try again later.",
            headers={"Retry-After": "1"},
        ) from exc

    auth.register_user(session, payload.email, password_hash)
    _no_store(response)
    return RegistrationResponse(message=REGISTRATION_MESSAGE)


@router.post("/login", response_model=LoginResponse)
async def login(
    request: Request,
    response: Response,
    payload: LoginRequest,
    settings: AuthSettingsDependency,
    session: SessionDependency,
) -> LoginResponse:
    require_trusted_origin(request, settings)
    limiter = auth.get_auth_rate_limiter()
    _rate_limit(
        limiter.admit_many(
            [
                (auth.login_client_rate_policy(settings), f"client:{client_peer_key(request)}"),
                (auth.login_account_rate_policy(settings), payload.email),
            ]
        )
    )
    auth.cleanup_sessions(session, settings)
    credential = auth.read_credentials(session, payload.email)
    await auth.verify_credentials(credential, payload.password.get_secret_value())

    replacement_hash = None
    if credential is not None and auth.should_rehash(credential.password_hash):
        try:
            replacement_hash = await hash_password_async(payload.password.get_secret_value())
        except PasswordHashCapacityError as exc:
            raise ApiError(
                429,
                "AUTH_WORK_LIMIT",
                "Authentication is busy. Try again later.",
                headers={"Retry-After": "1"},
            ) from exc

    previous_raw_token = None
    previous_cookie = request.cookies.get(settings.session_cookie_name)
    if previous_cookie:
        try:
            previous_raw_token = decode_token(previous_cookie)
        except SessionTokenError:
            previous_raw_token = None

    issue = auth.create_session(
        session,
        settings,
        credential,
        previous_raw_token=previous_raw_token,
        replacement_hash=(credential.password_hash, replacement_hash) if replacement_hash is not None else None,
    )
    _set_session_cookie(response, settings, issue.raw_token)
    _no_store(response)
    return LoginResponse(user=issue.user)


@router.get("/me", response_model=CurrentUserResponse)
def me(
    response: Response,
    authenticated: Annotated[auth.AuthenticatedSession, Depends(current_session)],
) -> CurrentUserResponse:
    _no_store(response)
    return authenticated.user_response()


@router.get("/csrf", response_model=CsrfResponse)
def csrf(
    response: Response,
    settings: AuthSettingsDependency,
    authenticated: Annotated[auth.AuthenticatedSession, Depends(current_session)],
) -> CsrfResponse:
    _no_store(response)
    secret = settings.csrf_secret.get_secret_value()  # validated by the dependency
    return CsrfResponse(csrf_token=derive_csrf_token(authenticated.raw_token, secret))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    settings: AuthSettingsDependency,
    session: SessionDependency,
    csrf_token: CsrfHeader = None,
) -> Response:
    require_trusted_origin(request, settings)
    authenticated = optional_current_session(request, settings, session)
    if authenticated is not None:
        secret = settings.csrf_secret.get_secret_value()
        if not verify_csrf_token(authenticated.raw_token, csrf_token, secret):
            raise ApiError(403, "CSRF_INVALID", "CSRF validation failed.")
        auth.revoke_session(session, authenticated.session_id)
    _clear_session_cookie(response, settings)
    _no_store(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
