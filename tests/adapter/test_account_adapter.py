from pathlib import Path

import pytest

from ytparser.adapters.account_adapter import (
    AccountAdministrationService,
    ForbiddenAccountOperation,
)
from ytparser.adapters.persistence import AccountCreationError, Persistence


def test_non_admin_cannot_create_or_list(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(identifier="admin", role="admin")
    service = AccountAdministrationService(persistence)

    with pytest.raises(ForbiddenAccountOperation):
        service.create("user", "alice", "x" * 24)
    with pytest.raises(ForbiddenAccountOperation):
        service.list("user")
    persistence.close()


def test_admin_creates_and_lists_without_password(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(identifier="admin", role="admin")
    library = tmp_path / "library"
    library.mkdir()
    service = AccountAdministrationService(persistence, library_root=library)

    created = service.create("admin", "alice", "une phrase de passe suffisamment longue")
    listed = service.list("admin")

    assert created.identifier == "alice"
    assert created.role == "user"
    assert [(item.identifier, item.role) for item in listed] == [
        ("admin", "admin"),
        ("alice", "user"),
    ]
    assert not hasattr(created, "password_hash")
    persistence.close()


def test_duplicate_admin_creation_is_rejected(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "server.sqlite")
    persistence.create_account(identifier="admin", role="admin")
    service = AccountAdministrationService(persistence)
    service.create("admin", "alice", "une phrase de passe suffisamment longue")
    with pytest.raises(AccountCreationError, match="déjà utilisé"):
        service.create("admin", "alice", "une autre phrase de passe suffisamment longue")
    persistence.close()
