"""Password policy and Argon2id password security primitives.

Passwords are treated as exact Unicode strings. They are not trimmed,
case-folded, normalized, or truncated before hashing. Lengths are measured in
Python Unicode code points. NFKC/case-folding is used only for comparison with
the small common-password blocklist; it never changes the password that is
hashed or verified.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from functools import lru_cache
from threading import BoundedSemaphore
from typing import Protocol
import unicodedata

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings


MIN_REGISTRATION_PASSWORD_LENGTH = 15
MAX_PASSWORD_LENGTH = 128

# This is intentionally small and maintainable for local development. It is
# not a substitute for a comprehensive compromised-password service.
COMMON_PASSWORDS = frozenset(
    {
        "correct horse battery staple",
        "passwordpassword",
        "qwertyuiopasdfgh",
        "123456789012345",
        "letmeinletmein!",
        "iloveyouiloveyou",
    }
)


class PasswordInputError(ValueError):
    """Raised when a password cannot be processed within input limits."""


class PasswordPolicyError(ValueError):
    """Raised when a registration password violates the policy."""


class MalformedPasswordHashError(ValueError):
    """Raised when a stored password hash is not a valid Argon2 hash."""


class PasswordHashCapacityError(RuntimeError):
    """Raised when bounded asynchronous hashing capacity is exhausted."""


class _PasswordHasherLike(Protocol):
    def hash(self, secret: str) -> str: ...

    def verify(self, hash: str, secret: str) -> bool: ...

    def check_needs_rehash(self, hash: str) -> bool: ...


@dataclass(frozen=True, slots=True)
class PasswordHashParameters:
    """Explicit Argon2id parameters used by the application."""

    memory_cost_kib: int = 64 * 1024
    time_cost: int = 3
    parallelism: int = 2
    hash_len: int = 32
    salt_len: int = 16


def _validate_password_input(password: object) -> str:
    if not isinstance(password, str):
        raise PasswordInputError("Password must be text.")
    if not password:
        raise PasswordInputError("Password must not be empty.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordInputError(f"Password must be at most {MAX_PASSWORD_LENGTH} characters.")
    return password


def validate_login_password(password: object) -> str:
    """Validate only the processing bounds required for login verification."""

    return _validate_password_input(password)


def validate_registration_password(password: object) -> str:
    """Validate the registration policy without changing the password value."""

    value = _validate_password_input(password)
    if len(value) < MIN_REGISTRATION_PASSWORD_LENGTH:
        raise PasswordPolicyError(
            f"Password must be at least {MIN_REGISTRATION_PASSWORD_LENGTH} characters."
        )

    blocklist_key = unicodedata.normalize("NFKC", value).casefold()
    if blocklist_key in COMMON_PASSWORDS:
        raise PasswordPolicyError("Password is too common. Choose a less predictable password.")
    return value


class PasswordSecurity:
    """Bounded synchronous Argon2id operations with async adapters."""

    def __init__(
        self,
        parameters: PasswordHashParameters | None = None,
        max_concurrency: int = 2,
        hasher: _PasswordHasherLike | None = None,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1.")
        self.parameters = parameters or PasswordHashParameters()
        self.max_concurrency = max_concurrency
        self._slots = BoundedSemaphore(max_concurrency)
        self._hasher = hasher or PasswordHasher(
            time_cost=self.parameters.time_cost,
            memory_cost=self.parameters.memory_cost_kib,
            parallelism=self.parameters.parallelism,
            hash_len=self.parameters.hash_len,
            salt_len=self.parameters.salt_len,
            type=Type.ID,
        )

    def hash_password(self, password: object) -> str:
        value = _validate_password_input(password)
        with self._slots:
            return self._hasher.hash(value)

    def verify_password(self, password: object, stored_hash: object) -> bool:
        value = _validate_password_input(password)
        if not isinstance(stored_hash, str) or not stored_hash:
            raise MalformedPasswordHashError("Stored password hash is malformed.")
        try:
            with self._slots:
                return bool(self._hasher.verify(stored_hash, value))
        except VerifyMismatchError:
            return False
        except (InvalidHashError, VerificationError, TypeError, ValueError) as exc:
            raise MalformedPasswordHashError("Stored password hash is malformed.") from exc

    def needs_rehash(self, stored_hash: object) -> bool:
        if not isinstance(stored_hash, str) or not stored_hash:
            raise MalformedPasswordHashError("Stored password hash is malformed.")
        try:
            return bool(self._hasher.check_needs_rehash(stored_hash))
        except (InvalidHashError, VerificationError, TypeError, ValueError) as exc:
            raise MalformedPasswordHashError("Stored password hash is malformed.") from exc

    def _hash_with_acquired_slot(self, value: str) -> str:
        try:
            return self._hasher.hash(value)
        finally:
            self._slots.release()

    def _verify_with_acquired_slot(self, value: str, stored_hash: str) -> bool:
        try:
            return bool(self._hasher.verify(stored_hash, value))
        finally:
            self._slots.release()

    async def hash_password_async(self, password: object) -> str:
        value = _validate_password_input(password)
        if not self._slots.acquire(blocking=False):
            raise PasswordHashCapacityError("Password hashing capacity is currently exhausted.")
        return await asyncio.to_thread(self._hash_with_acquired_slot, value)

    async def verify_password_async(self, password: object, stored_hash: object) -> bool:
        value = _validate_password_input(password)
        if not isinstance(stored_hash, str) or not stored_hash:
            raise MalformedPasswordHashError("Stored password hash is malformed.")
        if not self._slots.acquire(blocking=False):
            raise PasswordHashCapacityError("Password hashing capacity is currently exhausted.")
        try:
            return await asyncio.to_thread(self._verify_with_acquired_slot, value, stored_hash)
        except VerifyMismatchError:
            return False
        except (InvalidHashError, VerificationError, TypeError, ValueError) as exc:
            raise MalformedPasswordHashError("Stored password hash is malformed.") from exc


@lru_cache(maxsize=1)
def get_password_security() -> PasswordSecurity:
    settings = get_settings()
    return PasswordSecurity(
        parameters=PasswordHashParameters(
            memory_cost_kib=settings.argon2_memory_cost_kib,
            time_cost=settings.argon2_time_cost,
            parallelism=settings.argon2_parallelism,
        ),
        max_concurrency=settings.password_hash_max_concurrency,
    )


def hash_password(password: object) -> str:
    return get_password_security().hash_password(password)


def verify_password(password: object, stored_hash: object) -> bool:
    return get_password_security().verify_password(password, stored_hash)


def password_needs_rehash(stored_hash: object) -> bool:
    return get_password_security().needs_rehash(stored_hash)


async def hash_password_async(password: object) -> str:
    return await get_password_security().hash_password_async(password)


async def verify_password_async(password: object, stored_hash: object) -> bool:
    return await get_password_security().verify_password_async(password, stored_hash)
