from pathlib import Path

import pytest

from ytparser.adapters.persistence import AccountCreationError, Persistence


def test_records_survive_database_reopen(tmp_path: Path) -> None:
    database = tmp_path / "ytparser.sqlite"
    first = Persistence(database)
    account = first.create_account(
        identifier="alice",
        role="admin",
        account_id="user_alice",
    )
    plan = first.create_plan(
        owner_id=account.id,
        url="https://www.youtube.com/watch?v=example",
        metadata={"title": "Compilation"},
        plan_id="plan_private",
    )
    snapshot = first.create_snapshot(
        plan_id=plan.id,
        revision=1,
        tracklist={"tracks": [{"number": 1, "start": 0, "end": 12}]},
        source="chapters",
        warnings=["À vérifier"],
        snapshot_id="snapshot_one",
    )
    operation = first.create_operation(
        owner_id=account.id,
        plan_id=plan.id,
        operation_type="audio_preview",
        operation_id="operation_one",
    )
    first.close()

    second = Persistence(database)
    loaded_account = second.get_account(account.id)
    loaded_plan = second.get_plan(plan.id)
    loaded_snapshots = second.get_snapshots(plan.id)
    loaded_operation = second.get_operation(operation.id)

    assert loaded_account is not None
    assert loaded_account.identifier == "alice"
    assert loaded_plan is not None
    assert loaded_plan.url.endswith("example")
    assert [item.id for item in loaded_snapshots] == [snapshot.id]
    assert loaded_operation is not None
    assert loaded_operation.status == "attente"
    second.close()


def test_duplicate_identifier_is_rejected(tmp_path: Path) -> None:
    persistence = Persistence(tmp_path / "ytparser.sqlite")
    persistence.create_account(identifier="alice")
    with pytest.raises(AccountCreationError, match="déjà utilisé"):
        persistence.create_account(identifier="alice")
    persistence.close()


def test_existing_personal_library_folder_is_rejected(tmp_path: Path) -> None:
    library = tmp_path / "library"
    (library / "alice").mkdir(parents=True)
    persistence = Persistence(tmp_path / "ytparser.sqlite")
    with pytest.raises(AccountCreationError, match="existe déjà"):
        persistence.create_account(
            identifier="alice",
            library_root=library,
        )
    persistence.close()
