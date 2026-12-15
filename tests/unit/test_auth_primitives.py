from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import threading
import time

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import AuthenticationConfigurationError, Settings, get_authentication_settings
from app.core.csrf import derive_csrf_token, verify_csrf_token
from app.core.identity import EmailIdentityError, normalize_email, validate_email_identity
from app.core.passwords import (
    MalformedPasswordHashError,
    PasswordHashCapacityError,
    PasswordHashParameters,
    PasswordPolicyError,
    PasswordSecurity,
    validate_login_password,
    validate_registration_password,
)
from app.core.rate_limit import RateLimitPolicy, RateLimiter
from app.core.session_tokens import (
    SessionTokenError,
    decode_token,
    generate_raw_session_token,
    generate_session_token,
    hash_raw_session_token,
    hash_session_token,
)
from app.schemas.auth import LoginRequest, RegistrationRequest


def test_argon2id_hashes_and_verifies_password_without_normalization() -> None:
    security = PasswordSecurity(max_concurrency=1)
    password = "  Unicode password ☃ é  "
    stored_hash = security.hash_password(password)

    assert stored_hash.startswith("$argon2id$")
    assert security.verify_password(password, stored_hash) is True
    assert security.verify_password(password + "x", stored_hash) is False
    assert security.needs_rehash(stored_hash) is False


def test_malformed_hashes_are_not_silently_accepted() -> None:
    security = PasswordSecurity(max_concurrency=1)
    with pytest.raises(MalformedPasswordHashError):
        security.verify_password("valid input", "not-an-argon2-hash")
    with pytest.raises(MalformedPasswordHashError):
        security.needs_rehash("not-an-argon2-hash")


def test_rehash_detection_identifies_different_parameters() -> None:
    old_security = PasswordSecurity(
        PasswordHashParameters(memory_cost_kib=32 * 1024, time_cost=2, parallelism=1),
        max_concurrency=1,
    )
    current_security = PasswordSecurity(max_concurrency=1)
    stored_hash = old_security.hash_password("a valid password with spaces")
    assert current_security.needs_rehash(stored_hash) is True


def test_password_policy_boundaries_and_unicode_behavior() -> None:
    with pytest.raises(PasswordPolicyError):
        validate_registration_password("a" * 14)
    assert validate_registration_password("a" * 15) == "a" * 15
    assert validate_registration_password("  密密密 password ☃  ") == "  密密密 password ☃  "
    with pytest.raises(ValueError):
        validate_registration_password("a" * 129)
    with pytest.raises(PasswordPolicyError):
        validate_registration_password("Correct Horse Battery Staple")
    assert validate_login_password("short") == "short"


def test_auth_schemas_forbid_extra_fields_and_keep_passwords_secret() -> None:
    registration = RegistrationRequest(email="  User@Example.com ", password="a" * 15)
    assert registration.email == "user@example.com"
    assert isinstance(registration.password, SecretStr)
    assert registration.password.get_secret_value() == "a" * 15

    with pytest.raises(ValidationError):
        RegistrationRequest(email="user@example.com", password="a" * 15, owner_id="other")
    with pytest.raises(ValidationError):
        LoginRequest(email="user@example.com", password="")


def test_email_validation_uses_casefolded_library_normalization_without_dns_lookup(monkeypatch: pytest.MonkeyPatch) -> None:
    assert normalize_email("  User@Example.com ") == "user@example.com"
    identity = validate_email_identity("  User@Example.com ")
    assert identity.normalized == "User@example.com"
    assert identity.account_key == "user@example.com"
    with pytest.raises(EmailIdentityError):
        normalize_email("not an email")

    calls: list[bool] = []

    class Result:
        normalized = "user@example.com"

    def fake_validate_email(value: str, *, check_deliverability: bool):
        assert value == "user@example.com"
        calls.append(check_deliverability)
        return Result()

    monkeypatch.setattr("app.core.identity.validate_email", fake_validate_email)
    assert normalize_email(" user@example.com ") == "user@example.com"
    assert calls == [False]


def test_session_tokens_are_strict_and_sha256_hashed(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []

    def token_bytes(size: int) -> bytes:
        calls.append(size)
        return b"x" * size

    monkeypatch.setattr("app.core.session_tokens.secrets.token_bytes", token_bytes)
    encoded = generate_session_token()
    assert calls == [32]
    assert decode_token(encoded) == b"x" * 32
    assert hash_session_token(encoded) == sha256(b"x" * 32).digest()
    assert hash_raw_session_token(b"x" * 32) == sha256(b"x" * 32).digest()

    for malformed in (encoded + "=", "!" * len(encoded), "a", "a" * 44):
        with pytest.raises(SessionTokenError):
            decode_token(malformed)


def test_csrf_tokens_are_stable_session_bound_and_strict() -> None:
    secret = b"s" * 32
    first = generate_raw_session_token()
    second = generate_raw_session_token()
    first_token = derive_csrf_token(first, secret)

    assert derive_csrf_token(first, secret) == first_token
    assert derive_csrf_token(second, secret) != first_token
    assert verify_csrf_token(first, first_token, secret) is True
    assert verify_csrf_token(first, first_token + "x", secret) is False
    assert verify_csrf_token(first, "!", secret) is False
    assert verify_csrf_token(first, first_token + "=" , secret) is False
    assert verify_csrf_token(first, first_token, b"short") is False


def test_production_configuration_rejects_insecure_auth_settings() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", session_cookie_secure=False, csrf_secret="s" * 32)
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            session_cookie_secure=True,
            allow_development_registration=True,
            csrf_secret="s" * 32,
            trusted_frontend_origins=["https://app.example.com"],
        )

    settings = Settings(
        environment="production",
        session_cookie_secure=True,
        allow_development_registration=False,
        csrf_secret="s" * 32,
        session_cookie_name="__Host-task_manager_session",
        trusted_frontend_origins=["https://app.example.com"],
    )
    assert settings.session_absolute_lifetime_seconds == 604800
    assert settings.session_inactivity_timeout_seconds == 86400
    assert settings.session_activity_update_interval_seconds == 300


def test_authentication_configuration_rejects_missing_or_placeholder_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.core.config.get_settings", lambda: Settings(csrf_secret=None))
    with pytest.raises(AuthenticationConfigurationError):
        get_authentication_settings()

    monkeypatch.setattr(
        "app.core.config.get_settings",
        lambda: Settings(csrf_secret="replace-with-at-least-32-random-bytes"),
    )
    with pytest.raises(AuthenticationConfigurationError):
        get_authentication_settings()


def test_rate_limiter_threshold_expiration_and_capacity() -> None:
    now = [100.0]
    limiter = RateLimiter(max_entries=2, time_source=lambda: now[0])
    policy = RateLimitPolicy("login", 2, 60)

    assert limiter.check(policy, "account-a").allowed
    assert limiter.record_failure(policy, "account-a") is True
    assert limiter.record_failure(policy, "account-a") is True
    decision = limiter.check(policy, "account-a")
    assert decision.allowed is False
    assert decision.reason == "threshold"
    assert decision.retry_after_seconds == 60

    assert limiter.record_failure(policy, "account-b") is True
    assert limiter.record_failure(policy, "account-c") is False
    assert limiter.entry_count == 2

    now[0] += 61
    assert limiter.check(policy, "account-a").allowed
    assert limiter.entry_count == 0


def test_rate_limiter_is_thread_safe_and_bounds_entries() -> None:
    limiter = RateLimiter(max_entries=4)
    policy = RateLimitPolicy("registration", 10, 60)
    with ThreadPoolExecutor(max_workers=20) as executor:
        list(executor.map(lambda _: limiter.record_failure(policy, "same-key"), range(20)))
    assert limiter.entry_count == 1


def test_rate_limiter_admits_combined_buckets_atomically() -> None:
    limiter = RateLimiter(max_entries=2, time_source=lambda: 100.0)
    client_policy = RateLimitPolicy("client", 1, 60)
    account_policy = RateLimitPolicy("account", 1, 60)

    assert limiter.admit_many([(client_policy, "client-a"), (account_policy, "account-a")]).allowed
    blocked = limiter.admit_many([(client_policy, "client-a"), (account_policy, "account-b")])
    assert blocked.allowed is False
    assert blocked.reason == "threshold"
    assert limiter.entry_count == 2

    capacity_limiter = RateLimiter(max_entries=1, time_source=lambda: 100.0)
    assert capacity_limiter.admit_many([(client_policy, "client-a"), (account_policy, "account-a")]).allowed is False
    assert capacity_limiter.entry_count == 0


def test_password_hashing_concurrency_is_bounded() -> None:
    active = 0
    maximum = 0
    lock = threading.Lock()

    class FakeHasher:
        def hash(self, _secret: str) -> str:
            nonlocal active, maximum
            with lock:
                active += 1
                maximum = max(maximum, active)
            time.sleep(0.02)
            with lock:
                active -= 1
            return "fake-hash"

        def verify(self, _hash: str, _secret: str) -> bool:
            return True

        def check_needs_rehash(self, _hash: str) -> bool:
            return False

    security = PasswordSecurity(max_concurrency=2, hasher=FakeHasher())
    with ThreadPoolExecutor(max_workers=8) as executor:
        list(executor.map(lambda _: security.hash_password("bounded password"), range(8)))
    assert maximum <= 2


def test_async_password_adapter_offloads_work() -> None:
    security = PasswordSecurity(max_concurrency=1)
    result = asyncio.run(security.hash_password_async("an async password"))
    assert security.verify_password("an async password", result) is True


def test_async_password_hashing_rejects_excess_pending_work() -> None:
    started = threading.Event()
    release = threading.Event()

    class BlockingHasher:
        def hash(self, _secret: str) -> str:
            started.set()
            assert release.wait(timeout=2)
            return "fake-hash"

        def verify(self, _hash: str, _secret: str) -> bool:
            return True

        def check_needs_rehash(self, _hash: str) -> bool:
            return False

    security = PasswordSecurity(max_concurrency=1, hasher=BlockingHasher())

    async def exercise() -> None:
        first = asyncio.create_task(security.hash_password_async("first password"))
        await asyncio.to_thread(started.wait, 2)
        with pytest.raises(PasswordHashCapacityError):
            await security.hash_password_async("second password")
        release.set()
        assert await first == "fake-hash"

    asyncio.run(exercise())
