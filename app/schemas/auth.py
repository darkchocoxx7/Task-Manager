"""Authentication request and safe response schemas for later API wiring."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.core.identity import MAX_EMAIL_LENGTH, normalize_email
from app.core.passwords import validate_login_password, validate_registration_password


class RegistrationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    password: SecretStr

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: object) -> str:
        return normalize_email(value)

    @field_validator("password", mode="before")
    @classmethod
    def validate_password(cls, value: object) -> object:
        validate_registration_password(value)
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=MAX_EMAIL_LENGTH)
    password: SecretStr

    @field_validator("email", mode="before")
    @classmethod
    def validate_email(cls, value: object) -> str:
        return normalize_email(value)

    @field_validator("password", mode="before")
    @classmethod
    def validate_password(cls, value: object) -> object:
        validate_login_password(value)
        return value


class CurrentUserResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    email: str
    created_at: datetime


class RegistrationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str


class LoginResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user: CurrentUserResponse


class CsrfResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csrf_token: str
