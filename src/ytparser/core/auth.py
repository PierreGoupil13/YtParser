"""Pure validation and hashing rules for account passwords and identifiers."""

import unicodedata

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

MIN_PASSWORD_LENGTH = 24
MAX_PASSWORD_LENGTH = 128


class PasswordValidationError(ValueError):
    """A password does not satisfy the account policy."""


class IdentifierValidationError(ValueError):
    """An account identifier is unsafe or invalid."""


def normalize_password(password: str) -> str:
    """Normalize a password consistently across composed and decomposed Unicode."""
    if not isinstance(password, str):
        raise PasswordValidationError("Le mot de passe doit être une chaîne.")
    return unicodedata.normalize("NFKC", password)


def validate_password(password: str) -> str:
    """Validate and normalize a new password without imposing composition rules."""
    normalized = normalize_password(password)
    length = len(normalized)
    if length < MIN_PASSWORD_LENGTH:
        raise PasswordValidationError(
            f"Le mot de passe doit contenir au moins {MIN_PASSWORD_LENGTH} caractères."
        )
    if length > MAX_PASSWORD_LENGTH:
        raise PasswordValidationError(
            f"Le mot de passe ne doit pas dépasser {MAX_PASSWORD_LENGTH} caractères."
        )
    if normalized.startswith(" ") or normalized.endswith(" "):
        raise PasswordValidationError(
            "Le mot de passe ne doit pas commencer ni se terminer par un espace."
        )
    return normalized


def validate_identifier(identifier: str) -> str:
    """Require an identifier safe for a stable filesystem library folder."""
    if not isinstance(identifier, str) or not identifier:
        raise IdentifierValidationError("L'identifiant est obligatoire.")
    if len(identifier) > 128:
        raise IdentifierValidationError("L'identifiant ne doit pas dépasser 128 caractères.")
    normalized = unicodedata.normalize("NFKC", identifier)
    if normalized != identifier:
        raise IdentifierValidationError("L'identifiant ne doit pas utiliser de caractère Unicode.")
    if not all(
        character.isascii() and (character.isalnum() or character in "-_")
        for character in identifier
    ):
        raise IdentifierValidationError(
            "L'identifiant ne peut contenir que des lettres minuscules, chiffres, '-' ou '_'."
        )
    if identifier != identifier.lower():
        raise IdentifierValidationError("L'identifiant doit être entièrement en minuscules.")
    return identifier


def hash_password(password: str) -> str:
    """Normalize, validate and hash a password with Argon2id."""
    normalized = validate_password(password)
    return PasswordHasher().hash(normalized)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a normalized password against an Argon2 hash."""
    normalized = normalize_password(password)
    try:
        return PasswordHasher().verify(password_hash, normalized)
    except VerifyMismatchError:
        return False
