from __future__ import annotations

import warnings

import pytest
from getpass import GetPassWarning

from app.scripts import assign_legacy_owner as owner_cli


def test_secure_password_prompt_fails_closed_on_hidden_input_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    def warn_insecure_input(prompt: str) -> str:
        warnings.warn("hidden input unavailable", GetPassWarning)
        return "visible-input-that-must-not-be-accepted"

    monkeypatch.setattr(owner_cli, "getpass", warn_insecure_input)

    with pytest.raises(owner_cli.LegacyOwnerAssignmentError, match="Secure password entry is unavailable"):
        owner_cli._read_secure_password("Password: ")


@pytest.mark.parametrize("failure", [EOFError(), OSError("input unavailable")])
def test_secure_password_prompt_fails_closed_on_input_errors(
    monkeypatch: pytest.MonkeyPatch, failure: BaseException
) -> None:
    def fail_input(prompt: str) -> str:
        raise failure

    monkeypatch.setattr(owner_cli, "getpass", fail_input)

    with pytest.raises(owner_cli.LegacyOwnerAssignmentError, match="Secure password entry is unavailable"):
        owner_cli._read_secure_password("Password: ")
