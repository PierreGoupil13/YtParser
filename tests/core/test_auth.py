import pytest

from ytparser.adapters.auth_adapter import LoginAttemptGuard
from ytparser.core.auth import (
    IdentifierValidationError,
    PasswordValidationError,
    hash_password,
    validate_identifier,
    validate_password,
    verify_password,
)


@pytest.mark.parametrize("password", ["x" * 23, " " + "x" * 24, "x" * 24 + " "])
def test_invalid_password_is_rejected(password: str) -> None:
    with pytest.raises(PasswordValidationError):
        validate_password(password)


def test_password_over_128_is_rejected() -> None:
    with pytest.raises(PasswordValidationError, match="128"):
        validate_password("x" * 129)


def test_password_is_normalized_and_hashed() -> None:
    password = "é" * 24
    hashed = hash_password(password)
    assert verify_password(hashed, "e\u0301" * 24)


@pytest.mark.parametrize("length", [24, 128])
def test_password_boundaries_are_valid(length: int) -> None:
    assert len(validate_password("x" * length)) == length


@pytest.mark.parametrize("identifier", ["Alice", "bad/name", "..", "équipe", ""])
def test_invalid_identifier_is_rejected(identifier: str) -> None:
    with pytest.raises(IdentifierValidationError):
        validate_identifier(identifier)


def test_login_attempt_success_resets_failures_and_restart_clears_block() -> None:
    guard = LoginAttemptGuard(max_failures=2, block_seconds=300)
    guard.record_failure("testclient")
    guard.record_success("testclient")
    assert guard.remaining_seconds("testclient") == 0
    guard.record_failure("testclient")
    guard.record_failure("testclient")
    assert guard.remaining_seconds("testclient") > 0

    restarted = LoginAttemptGuard(max_failures=2, block_seconds=300)
    assert restarted.remaining_seconds("testclient") == 0
