from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AuthenticationConfigurationError(RuntimeError):
    """Raised when authentication endpoints lack safe runtime configuration."""


class Settings(BaseSettings):
    """Environment-backed settings for the backend and auth foundation."""

    database_runtime_url: str = ""
    database_migration_url: str = ""
    database_pool_size: int = Field(default=5, gt=0)
    database_max_overflow: int = Field(default=10, ge=0)
    database_pool_timeout_seconds: int = Field(default=30, gt=0)
    database_pool_recycle_seconds: int = Field(default=1800, gt=0)

    # Authentication configuration is optional while V3 routes remain active.
    # Authentication integration must require the security-sensitive values.
    environment: Literal["development", "production"] = "development"
    allow_development_registration: bool = True
    session_absolute_lifetime_seconds: int = Field(default=7 * 24 * 60 * 60, gt=0)
    session_inactivity_timeout_seconds: int = Field(default=24 * 60 * 60, gt=0)
    session_activity_update_interval_seconds: int = Field(default=5 * 60, gt=0)
    session_cookie_name: str = "task_manager_session"
    session_cookie_secure: bool = False
    trusted_frontend_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )
    csrf_secret: SecretStr | None = Field(default=None, repr=False)
    login_rate_limit_attempts: int = Field(default=5, gt=0)
    login_rate_limit_window_seconds: int = Field(default=15 * 60, gt=0)
    registration_rate_limit_attempts: int = Field(default=5, gt=0)
    registration_rate_limit_window_seconds: int = Field(default=60 * 60, gt=0)
    rate_limit_max_entries: int = Field(default=10_000, ge=100, le=100_000)
    password_hash_max_concurrency: int = Field(default=2, ge=1, le=16)
    argon2_memory_cost_kib: int = Field(default=64 * 1024, ge=19 * 1024, le=1024 * 1024)
    argon2_time_cost: int = Field(default=3, ge=2, le=10)
    argon2_parallelism: int = Field(default=2, ge=1, le=8)

    @field_validator("session_cookie_name")
    @classmethod
    def validate_cookie_name(cls, value: str) -> str:
        if not value or len(value) > 64 or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in value):
            raise ValueError("session_cookie_name must contain only ASCII letters, digits, underscores, or hyphens.")
        return value

    @field_validator("trusted_frontend_origins")
    @classmethod
    def validate_trusted_origins(cls, value: list[str]) -> list[str]:
        if not value or len(value) > 20:
            raise ValueError("trusted_frontend_origins must contain between 1 and 20 explicit origins.")
        for origin in value:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or parsed.hostname is None
            ):
                raise ValueError("trusted_frontend_origins must contain explicit HTTP(S) origins without paths or credentials.")
        return value

    @model_validator(mode="after")
    def validate_security_configuration(self) -> "Settings":
        if self.session_inactivity_timeout_seconds > self.session_absolute_lifetime_seconds:
            raise ValueError("session inactivity timeout cannot exceed the absolute session lifetime.")
        if self.session_activity_update_interval_seconds > self.session_inactivity_timeout_seconds:
            raise ValueError("session activity update interval cannot exceed the inactivity timeout.")

        if self.csrf_secret is not None and len(self.csrf_secret.get_secret_value().encode("utf-8")) < 32:
            raise ValueError("csrf_secret must contain at least 256 bits of secret material.")

        if self.session_cookie_name.startswith("__Host-") and not self.session_cookie_secure:
            raise ValueError("__Host- session cookies require secure cookies.")

        if self.environment == "production":
            if not self.session_cookie_secure:
                raise ValueError("production requires secure session cookies.")
            if self.allow_development_registration:
                raise ValueError("production cannot permit development self-registration.")
            if self.csrf_secret is None:
                raise ValueError("production requires an explicit csrf_secret.")
            if not self.session_cookie_name.startswith("__Host-"):
                raise ValueError("production session cookies must use the __Host- prefix.")
            if any(not origin.lower().startswith("https://") for origin in self.trusted_frontend_origins):
                raise ValueError("production trusted frontend origins must use HTTPS.")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def get_authentication_settings() -> Settings:
    """Return settings safe enough to serve authentication endpoints."""

    settings = get_settings()
    if settings.csrf_secret is None:
        raise AuthenticationConfigurationError("Authentication CSRF secret is not configured.")
    secret = settings.csrf_secret.get_secret_value().lower()
    if secret.startswith("replace-with"):
        raise AuthenticationConfigurationError("Authentication CSRF secret is still a placeholder.")
    if not settings.trusted_frontend_origins:
        raise AuthenticationConfigurationError("Authentication trusted origins are not configured.")
    return settings
