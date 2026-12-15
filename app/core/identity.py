"""Email identity validation for first-party accounts."""

from __future__ import annotations

from dataclasses import dataclass

from email_validator import EmailNotValidError, validate_email


MAX_EMAIL_LENGTH = 254


class EmailIdentityError(ValueError):
    """Raised when an account email is invalid or exceeds storage limits."""


@dataclass(frozen=True, slots=True)
class EmailIdentity:
    """Validated email values used for display and account lookup."""

    normalized: str
    account_key: str


def normalize_email(value: object) -> str:
    """Return the case-insensitive account key for a validated email.

    email-validator supplies the first normalized representation. The account
    identity then applies Unicode case folding only. No provider-specific
    transformations such as Gmail dot or plus-address removal are applied.
    Deliverability is deliberately not checked; this does not verify ownership.
    """

    return validate_email_identity(value).account_key


def validate_email_identity(value: object) -> EmailIdentity:
    if not isinstance(value, str):
        raise EmailIdentityError("Email address must be text.")
    trimmed = value.strip()
    if not trimmed or len(trimmed) > MAX_EMAIL_LENGTH:
        raise EmailIdentityError("Email address is invalid.")
    try:
        result = validate_email(trimmed, check_deliverability=False)
    except EmailNotValidError as exc:
        raise EmailIdentityError("Email address is invalid.") from exc

    normalized = result.normalized
    account_key = normalized.casefold()
    if len(account_key) > MAX_EMAIL_LENGTH:
        raise EmailIdentityError("Email address is invalid.")
    return EmailIdentity(normalized=normalized, account_key=account_key)
