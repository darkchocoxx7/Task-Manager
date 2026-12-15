from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
import os
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool


ROOT = Path(__file__).resolve().parents[2]


class AuthTestSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env.test",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    test_database_name: str
    test_database_migration_user: str
    test_database_runtime_user: str
    test_database_migration_url: str
    test_database_runtime_url: str


test_settings = AuthTestSettings()
assert test_settings.test_database_name == "task_manager_test"
assert test_settings.test_database_runtime_user == "task_manager_test_runtime"
runtime_url = make_url(test_settings.test_database_runtime_url)
assert runtime_url.database == "task_manager_test"
assert runtime_url.username == "task_manager_test_runtime"
assert runtime_url.host in {"127.0.0.1", "localhost"}
migration_url = make_url(test_settings.test_database_migration_url)
assert migration_url.database == "task_manager_test"
assert migration_url.username == "task_manager_test_migration"
assert migration_url.host in {"127.0.0.1", "localhost"}

os.environ["ENVIRONMENT"] = "development"
os.environ["ALLOW_DEVELOPMENT_REGISTRATION"] = "true"
os.environ["SESSION_COOKIE_SECURE"] = "false"
os.environ["CSRF_SECRET"] = "phase4-isolated-test-secret-material-0123456789"
os.environ["TRUSTED_FRONTEND_ORIGINS"] = '["http://localhost:3000", "http://127.0.0.1:3000"]'

from app.api.dependencies import get_db_session  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.session_tokens import decode_token  # noqa: E402
from app.db.session import DatabaseUnavailableError  # noqa: E402
from app.main import app  # noqa: E402
from app.services import auth  # noqa: E402


pytestmark = pytest.mark.integration
ORIGIN = "http://localhost:3000"
PASSWORD = "a synthetic phase four password"
EMAIL = "auth-api@example.com"


def _engine() -> Engine:
    return create_engine(test_settings.test_database_runtime_url, poolclass=NullPool, pool_pre_ping=True)


def _cleanup(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM app.tasks"))
        connection.execute(text("DELETE FROM app.projects"))
        connection.execute(text("DELETE FROM app.sessions"))
        connection.execute(text("DELETE FROM app.users"))


@pytest.fixture(scope="module")
def runtime_engine() -> Generator[Engine, None, None]:
    engine = _engine()
    migration_engine = create_engine(test_settings.test_database_migration_url, poolclass=NullPool, pool_pre_ping=True)
    with engine.connect() as connection:
        assert tuple(connection.execute(text("SELECT current_database(), current_user")).one()) == (
            "task_manager_test",
            "task_manager_test_runtime",
        )
    with migration_engine.connect() as connection:
        assert tuple(connection.execute(text("SELECT current_database(), current_user")).one()) == (
            "task_manager_test",
            "task_manager_test_migration",
        )
        assert connection.execute(text("SELECT version_num FROM app.alembic_version")).scalar_one() == "a0b3c4d5e6f7"
    migration_engine.dispose()
    _cleanup(engine)
    yield engine
    _cleanup(engine)
    engine.dispose()


@pytest.fixture(autouse=True)
def reset_auth_state(runtime_engine: Engine) -> Generator[None, None, None]:
    _cleanup(runtime_engine)
    get_settings.cache_clear()
    auth.get_auth_rate_limiter.cache_clear()
    yield
    _cleanup(runtime_engine)


@pytest.fixture
def client(runtime_engine: Engine) -> Generator[TestClient, None, None]:
    factory = sessionmaker(bind=runtime_engine, autoflush=False, expire_on_commit=False)

    def override_session() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db_session, None)


def _register(client: TestClient, email: str = EMAIL) -> object:
    return client.post(
        "/api/v1/auth/register",
        headers={"Origin": ORIGIN},
        json={"email": email, "password": PASSWORD},
    )


def _login(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> object:
    return client.post(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN},
        json={"email": email, "password": password},
    )


def test_registration_is_origin_protected_and_does_not_create_a_session(client: TestClient, runtime_engine: Engine) -> None:
    missing_origin = client.post(
        "/api/v1/auth/register",
        json={"email": EMAIL, "password": PASSWORD},
    )
    assert missing_origin.status_code == 403

    result = _register(client)
    assert result.status_code == 200
    assert "not been verified" in result.json()["message"]
    assert "set-cookie" not in result.headers
    with runtime_engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM app.users")).scalar_one() == 1
        assert connection.execute(text("SELECT count(*) FROM app.sessions")).scalar_one() == 0


def test_duplicate_registration_is_generic_and_unexpected_fields_are_rejected(client: TestClient) -> None:
    assert _register(client).status_code == 200
    duplicate = _register(client, " AUTH-API@EXAMPLE.COM ")
    assert duplicate.status_code == 200
    assert duplicate.json() == {
        "message": "Registration request processed. Email ownership has not been verified."
    }

    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": ORIGIN},
        json={"email": "extra@example.com", "password": "sensitive password value", "owner_id": "attacker"},
    )
    assert response.status_code == 422
    assert "sensitive password value" not in response.text


def test_login_me_csrf_and_cookie_are_safe(client: TestClient, runtime_engine: Engine) -> None:
    assert _register(client).status_code == 200
    login = _login(client)
    assert login.status_code == 200
    assert "session" not in login.json()
    set_cookie = login.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert "path=/" in set_cookie
    assert "domain=" not in set_cookie
    assert "secure" not in set_cookie

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.headers["cache-control"] == "no-store"
    assert set(me.json()) == {"id", "email", "created_at"}
    assert "password" not in me.text.lower()

    csrf = client.get("/api/v1/auth/csrf")
    assert csrf.status_code == 200
    assert csrf.headers["cache-control"] == "no-store"
    token = csrf.json()["csrf_token"]
    assert token and "session" not in csrf.text.lower()

    encoded_token = client.cookies.get("task_manager_session")
    assert encoded_token is not None
    raw_token = decode_token(encoded_token)
    with runtime_engine.connect() as connection:
        stored_hash = connection.execute(text("SELECT token_hash FROM app.sessions")).scalar_one()
    assert stored_hash == sha256(raw_token).digest()
    assert len(stored_hash) == 32


def test_unknown_and_incorrect_password_fail_generically(client: TestClient) -> None:
    assert _register(client).status_code == 200
    incorrect = _login(client, EMAIL, "an incorrect synthetic password")
    unknown = _login(client, "unknown@example.com")
    assert incorrect.status_code == unknown.status_code == 401
    assert incorrect.json() == unknown.json() == {
        "detail": {"code": "AUTHENTICATION_FAILED", "message": "Invalid email or password."}
    }


def test_csrf_protects_logout_and_logout_revokes_only_current_session(client: TestClient) -> None:
    assert _register(client).status_code == 200
    assert _login(client).status_code == 200
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]

    rejected = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": "invalid"},
    )
    assert rejected.status_code == 403
    assert client.get("/api/v1/auth/me").status_code == 200

    logged_out = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert logged_out.status_code == 204
    assert "max-age=0" in logged_out.headers["set-cookie"].lower()
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/logout", headers={"Origin": ORIGIN}).status_code == 204


def test_multiple_devices_are_independent_but_same_browser_login_replaces_prior_session(
    client: TestClient,
    runtime_engine: Engine,
) -> None:
    assert _register(client).status_code == 200
    first_login = _login(client)
    assert first_login.status_code == 200
    first_cookie = client.cookies.get("task_manager_session")

    second_device = TestClient(app, raise_server_exceptions=False)
    factory = sessionmaker(bind=runtime_engine, autoflush=False, expire_on_commit=False)

    def override_session() -> Generator[Session, None, None]:
        with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_session
    try:
        with second_device:
            assert _login(second_device).status_code == 200
            second_cookie = second_device.cookies.get("task_manager_session")
            assert second_cookie != first_cookie
            assert _login(client).status_code == 200
            assert client.get("/api/v1/auth/me").status_code == 200
            assert second_device.get("/api/v1/auth/me").status_code == 200
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    with runtime_engine.connect() as connection:
        active_count = connection.execute(
            text("SELECT count(*) FROM app.sessions WHERE revoked_at IS NULL")
        ).scalar_one()
        revoked_count = connection.execute(
            text("SELECT count(*) FROM app.sessions WHERE revoked_at IS NOT NULL")
        ).scalar_one()
    assert active_count == 2
    assert revoked_count == 1


def test_expired_and_revoked_sessions_return_401(client: TestClient, runtime_engine: Engine) -> None:
    assert _register(client).status_code == 200
    assert _login(client).status_code == 200
    encoded = client.cookies.get("task_manager_session")
    assert encoded is not None
    digest = sha256(decode_token(encoded)).digest()

    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE app.sessions SET "
                "created_at = now() - interval '2 seconds', "
                "last_seen_at = now() - interval '2 seconds', "
                "expires_at = now() - interval '1 second' "
                "WHERE token_hash = :token_hash"
            ),
            {"token_hash": digest},
        )
    assert client.get("/api/v1/auth/me").status_code == 401

    assert _login(client).status_code == 200
    encoded = client.cookies.get("task_manager_session")
    assert encoded is not None
    digest = sha256(decode_token(encoded)).digest()
    with runtime_engine.begin() as connection:
        connection.execute(
            text("UPDATE app.sessions SET revoked_at = now() WHERE token_hash = :token_hash"),
            {"token_hash": digest},
        )
    assert client.get("/api/v1/auth/me").status_code == 401


def test_missing_and_malformed_session_credentials_return_generic_401(client: TestClient) -> None:
    assert client.get("/api/v1/auth/me").status_code == 401
    client.cookies.set("task_manager_session", "not-a-canonical-token")
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json() == {
        "detail": {"code": "AUTHENTICATION_REQUIRED", "message": "Authentication is required."}
    }


def test_validation_errors_do_not_echo_sensitive_passwords(client: TestClient) -> None:
    sensitive = "sensitive password value"
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": ORIGIN},
        json={"email": "not-an-email", "password": sensitive},
    )
    assert response.status_code == 422
    assert sensitive not in response.text
    assert "password" not in response.text.lower()


def test_database_failures_do_not_masquerade_as_missing_credentials(client: TestClient) -> None:
    def unavailable_session() -> Generator[Session, None, None]:
        raise DatabaseUnavailableError("synthetic database failure")
        yield  # pragma: no cover

    app.dependency_overrides[get_db_session] = unavailable_session
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 503
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["detail"]["code"] == "DATABASE_UNAVAILABLE"


def test_auth_rate_limit_is_applied_before_hashing(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    limiter = auth.RateLimiter(max_entries=20)
    monkeypatch.setattr(auth, "get_auth_rate_limiter", lambda: limiter)
    monkeypatch.setattr(auth, "registration_rate_policy", lambda _settings: auth.RateLimitPolicy("registration", 1, 60))

    assert _register(client, "limit-one@example.com").status_code == 200
    blocked = _register(client, "limit-two@example.com")
    assert blocked.status_code == 429
    assert blocked.headers["retry-after"]


def test_cleanup_removes_only_unusable_sessions(runtime_engine: Engine) -> None:
    user_id = uuid4()
    with runtime_engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO app.users (id, email, email_normalized, password_hash) "
                "VALUES (:id, 'cleanup@example.com', 'cleanup@example.com', 'synthetic-hash')"
            ),
            {"id": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO app.sessions "
                "(id, user_id, token_hash, created_at, last_seen_at, expires_at, revoked_at) "
                "VALUES "
                "(:expired, :user_id, :expired_hash, now() - interval '2 days', now() - interval '1 day', now() - interval '1 second', NULL), "
                "(:active, :user_id, :active_hash, now() - interval '2 days', now(), now() + interval '1 day', NULL)"
            ),
            {
                "expired": uuid4(),
                "active": uuid4(),
                "user_id": user_id,
                "expired_hash": b"e" * 32,
                "active_hash": b"a" * 32,
            },
        )

    settings = get_settings()
    with Session(runtime_engine, autoflush=False, expire_on_commit=False) as session:
        removed = auth.cleanup_sessions(session, settings, batch_size=1)
    assert removed == 1
    with runtime_engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM app.sessions")).scalar_one() == 1
