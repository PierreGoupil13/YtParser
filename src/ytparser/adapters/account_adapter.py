"""Application service for administrative account operations."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from sqlalchemy import select

from ytparser.adapters.persistence import Account, Persistence
from ytparser.core.auth import hash_password


def orphaned_libraries(persistence: Persistence, library_root: Path) -> list[str]:
    identifiers = {name.casefold() for name in persistence.account_identifiers()}
    return sorted(
        (
            path.name
            for path in library_root.iterdir()
            if path.is_dir() and path.name.casefold() not in identifiers
        ),
        key=str.casefold,
    )


class ForbiddenAccountOperation(PermissionError):
    """The authenticated account is not an administrator."""


@dataclass(frozen=True, slots=True)
class PublicAccount:
    id: str
    identifier: str
    role: str


class AccountAdministrationService:
    """Create and list accounts only for a caller with the admin role."""

    def __init__(self, persistence: Persistence, library_root: Path | None = None) -> None:
        self.persistence = persistence
        self.library_root = library_root

    def create(
        self,
        caller_role: str,
        identifier: str,
        password: str,
        role: Literal["user", "admin"] = "user",
    ) -> PublicAccount:
        if caller_role != "admin":
            raise ForbiddenAccountOperation("Réservé aux administrateurs.")
        password_hash = hash_password(password)
        account = self.persistence.create_account(
            identifier=identifier,
            role=role,
            password_hash=password_hash,
            library_root=self.library_root,
        )
        return PublicAccount(
            id=account.id,
            identifier=account.identifier,
            role=account.role,
        )

    def list(self, caller_role: str) -> tuple[PublicAccount, ...]:
        if caller_role != "admin":
            raise ForbiddenAccountOperation("Réservé aux administrateurs.")
        with self.persistence.session_factory() as session:
            accounts = list(session.scalars(select(Account)))
        return tuple(
            PublicAccount(id=account.id, identifier=account.identifier, role=account.role)
            for account in accounts
        )
