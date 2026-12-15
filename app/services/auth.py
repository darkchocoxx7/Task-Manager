"""Authentication services and session lifecycle operations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from uuid import UUID

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_authentication_settings
from app.core.errors import ApiError
from app.core.passwords import (
    MalformedPasswordHashError,
    PasswordHashCapacityError,
    password_needs_rehash,
    verify_password_async,
)
from app.core.rate_limit import RateLimitDecision, RateLimitPolicy, RateLimiter
from app.core.session_tokens import (
    generate_raw_session_token,
    hash_raw_session_token,
)
from app.models import User, UserSession
from app.schemas.auth import CurrentUserResponse


DUMMY_PASSWORD_HASH = "$argon2id$v=19$m=65536,t=3,p=2$TV/QUol3gyMkr4dUoT/ckw$GyItzTg8LZgHszmJpAhocaSWg/trfxTbKoTwqzCYGyQ"
SESSION_CLEANUP_BATCH_SIZE = 100
REVOKED_SESSION_RETENTION_SECONDS = 7 * 24 * 60 * 60


class InvalidSessionError(ValueError):
    """Raised when a session credential is absent, expired, or revoked."""


@dataclass(frozen=True, slots=True)
class CredentialRecord:
    user_id: UUID
    email: str
    created_at: datetime
    password_hash: str


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    session_id: UUID
    user_id: UUID
    email: str
    user_created_at: datetime
    raw_token: bytes
    last_seen_at: datetime
    expires_at: datetime

    def user_response(self) -> CurrentUserResponse:
        return CurrentUserResponse(
            id=str(self.user_id),
            email=self.email,
            created_at=self.user_created_at,
        )


@dataclass(frozen=True, slots=True)
class SessionIssue:
    raw_token: bytes
    user: CurrentUserResponse


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def registration_rate_policy(settings: Settings) -> RateLimitPolicy:
    return RateLimitPolicy(
        "registration-client",
        settings.registration_rate_limit_attempts,
        settings.registration_rate_limit_window_seconds,
    )


def login_client_rate_policy(settings: Settings) -> RateLimitPolicy:
    return RateLimitPolicy(
        "login-client",
        settings.login_rate_limit_attempts,
        settings.login_rate_limit_window_seconds,
    )


def login_account_rate_policy(settings: Settings) -> RateLimitPolicy:
    return RateLimitPolicy(
        "login-account",
        settings.login_rate_limit_attempts,
        settings.login_rate_limit_window_seconds,
    )


@lru_cache(maxsize=1)
def get_auth_rate_limiter() -> RateLimiter:
    settings = get_authentication_settings()
    return RateLimiter(max_entries=settings.rate_limit_max_entries)


def rate_limit_error(decision: RateLimitDecision) -> ApiError:
    retry_after = decision.retry_after_seconds or 1
    return ApiError(
        429,
        "AUTH_RATE_LIMITED",
        "Too many authentication attempts. Try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def read_credentials(session: Session, email_normalized: str) -> CredentialRecord | None:
    """Read only credential data in a bounded transaction."""

    with session.begin():
        row = session.execute(
            select(User.id, User.email, User.created_at, User.password_hash).where(
                User.email_normalized == email_normalized
            )
        ).one_or_none()
    if row is None:
        return None
    return CredentialRecord(
        user_id=row.id,
        email=row.email,
        created_at=row.created_at,
        password_hash=row.password_hash,
    )


def register_user(session: Session, email_normalized: str, password_hash: str) -> bool:
    """Create a user atomically; return false for a uniqueness conflict."""

    try:
        with session.begin():
            session.add(
                User(
                    email=email_normalized,
                    email_normalized=email_normalized,
                    password_hash=password_hash,
                )
            )
            session.flush()
    except IntegrityError:
        return False
    return True


def _session_expiry(settings: Settings, created_at: datetime) -> datetime:
    return created_at + timedelta(seconds=settings.session_absolute_lifetime_seconds)


def create_session(
    session: Session,
    settings: Settings,
    credential: CredentialRecord,
    previous_raw_token: bytes | None = None,
    replacement_hash: tuple[str, str] | None = None,
) -> SessionIssue:
    """Create a fresh session and optionally replace the browser session."""

    for _ in range(3):
        raw_token = generate_raw_session_token()
        token_hash = hash_raw_session_token(raw_token)
        created_at = utc_now()
        expires_at = _session_expiry(settings, created_at)
        try:
            with session.begin():
                if replacement_hash is not None:
                    session.execute(
                        update(User)
                        .where(
                            User.id == credential.user_id,
                            User.password_hash == replacement_hash[0],
                        )
                        .values(password_hash=replacement_hash[1])
                    )
                if previous_raw_token is not None:
                    session.execute(
                        update(UserSession)
                        .where(
                            UserSession.token_hash == hash_raw_session_token(previous_raw_token),
                            UserSession.revoked_at.is_(None),
                            UserSession.expires_at > created_at,
                        )
                        .values(revoked_at=created_at)
                    )
                session.add(
                    UserSession(
                        user_id=credential.user_id,
                        token_hash=token_hash,
                        created_at=created_at,
                        last_seen_at=created_at,
                        expires_at=expires_at,
                    )
                )
                session.flush()
            return SessionIssue(raw_token=raw_token, user=CurrentUserResponse(
                id=str(credential.user_id),
                email=credential.email,
                created_at=credential.created_at,
            ))
        except IntegrityError:
            continue
    raise ApiError(500, "SESSION_CREATION_FAILED", "Authentication could not be completed.")


def _authentication_failure() -> ApiError:
    return ApiError(401, "AUTHENTICATION_FAILED", "Invalid email or password.")


async def verify_credentials(
    credential: CredentialRecord | None,
    password: str,
) -> bool:
    stored_hash = credential.password_hash if credential is not None else DUMMY_PASSWORD_HASH
    try:
        verified = await verify_password_async(password, stored_hash)
    except PasswordHashCapacityError as exc:
        raise ApiError(
            429,
            "AUTH_WORK_LIMIT",
            "Authentication is busy. Try again later.",
            headers={"Retry-After": "1"},
        ) from exc
    except MalformedPasswordHashError as exc:
        raise ApiError(500, "AUTHENTICATION_ERROR", "Authentication could not be completed.") from exc
    if credential is None or not verified:
        raise _authentication_failure()
    return True


def should_rehash(password_hash: str) -> bool:
    try:
        return password_needs_rehash(password_hash)
    except MalformedPasswordHashError as exc:
        raise ApiError(500, "AUTHENTICATION_ERROR", "Authentication could not be completed.") from exc


def load_authenticated_session(
    session: Session,
    settings: Settings,
    raw_token: bytes,
) -> AuthenticatedSession:
    now = utc_now()
    inactivity_cutoff = now - timedelta(seconds=settings.session_inactivity_timeout_seconds)
    token_hash = hash_raw_session_token(raw_token)
    with session.begin():
        row = session.execute(
            select(
                UserSession.id,
                UserSession.user_id,
                User.email,
                User.created_at,
                UserSession.last_seen_at,
                UserSession.expires_at,
                UserSession.revoked_at,
            )
            .join(User, User.id == UserSession.user_id)
            .where(UserSession.token_hash == token_hash)
        ).one_or_none()
        if row is None:
            raise InvalidSessionError("Session is not valid.")
        if (
            row.revoked_at is not None
            or row.expires_at <= now
            or row.last_seen_at <= inactivity_cutoff
        ):
            raise InvalidSessionError("Session is not valid.")

        if now - row.last_seen_at >= timedelta(seconds=settings.session_activity_update_interval_seconds):
            session.execute(
                update(UserSession)
                .where(
                    UserSession.id == row.id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                    UserSession.last_seen_at == row.last_seen_at,
                    UserSession.last_seen_at > inactivity_cutoff,
                )
                .values(last_seen_at=now)
            )
        return AuthenticatedSession(
            session_id=row.id,
            user_id=row.user_id,
            email=row.email,
            user_created_at=row.created_at,
            raw_token=raw_token,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
        )


def revoke_session(session: Session, session_id: UUID) -> bool:
    now = utc_now()
    with session.begin():
        result = session.execute(
            update(UserSession)
            .where(UserSession.id == session_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
    return bool(result.rowcount)


def cleanup_sessions(
    session: Session,
    settings: Settings,
    batch_size: int = SESSION_CLEANUP_BATCH_SIZE,
) -> int:
    """Delete at most one bounded batch of unusable sessions."""

    if batch_size < 1 or batch_size > SESSION_CLEANUP_BATCH_SIZE:
        raise ValueError(f"batch_size must be between 1 and {SESSION_CLEANUP_BATCH_SIZE}.")

    now = utc_now()
    inactivity_cutoff = now - timedelta(seconds=settings.session_inactivity_timeout_seconds)
    revoked_cutoff = now - timedelta(seconds=REVOKED_SESSION_RETENTION_SECONDS)
    candidates = (
        select(UserSession.id)
        .where(
            or_(
                UserSession.expires_at <= now,
                UserSession.last_seen_at <= inactivity_cutoff,
                and_(
                    UserSession.revoked_at.is_not(None),
                    UserSession.revoked_at <= revoked_cutoff,
                ),
            )
        )
        .order_by(UserSession.expires_at, UserSession.id)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
        .cte("expired_session_candidates")
    )
    with session.begin():
        result = session.execute(
            delete(UserSession).where(UserSession.id.in_(select(candidates.c.id)))
        )
    return int(result.rowcount or 0)
