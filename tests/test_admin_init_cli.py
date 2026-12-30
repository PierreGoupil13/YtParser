from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from ytparser.adapters.persistence import Persistence
from ytparser.cli import app
from ytparser.core.auth import verify_password

runner = CliRunner()


def test_init_admin_is_interactive_masked_and_does_not_print_password(tmp_path: Path) -> None:
    database = tmp_path / "server.sqlite"
    password = "une phrase de passe suffisamment longue"
    result = runner.invoke(
        app,
        ["init-admin", "--database", str(database)],
        input=f"admin\n{password}\n{password}\n",
    )

    assert result.exit_code == 0, result.output
    assert "Administrateur créé : admin" in result.output
    assert password not in result.output

    persistence = Persistence(database)
    account = persistence.get_account_by_identifier("admin")
    assert account is not None
    assert account.role == "admin"
    assert account.password_hash is not None
    assert password not in account.password_hash
    assert verify_password(account.password_hash, password)
    persistence.close()


def test_orphaned_libraries_lists_deleted_accounts_without_touching_files(tmp_path: Path) -> None:
    database = tmp_path / "server.sqlite"
    persistence = Persistence(database)
    former = persistence.create_account("former")
    persistence.create_account("active")
    job = persistence.request_account_deletion(former.id)
    assert job is not None
    persistence.complete_account_deletion(job)
    persistence.close()

    library = tmp_path / "library"
    for directory in (library / "former", library / "ACTIVE"):
        directory.mkdir(parents=True)
        (directory / "01.m4a").write_bytes(b"piste")
    (library / "info.txt").write_text("Jellyfin", encoding="utf-8")
    files_before = {
        path.relative_to(library): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in library.rglob("*")
        if path.is_file()
    }
    arguments = [
        "bibliotheques-orphelines",
        "--database",
        str(database),
        "--library-root",
        str(library),
    ]
    result = runner.invoke(app, arguments)
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["former"]
    assert {
        path.relative_to(library): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in library.rglob("*")
        if path.is_file()
    } == files_before


def test_serve_uses_validated_listen_configuration_without_trusting_uvicorn_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library, archive = tmp_path / "library", tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    for key in ("LIBRARY_ROOT", "ARCHIVE_ROOT", "LISTEN_HOST", "VPN_HOST", "LISTEN_PORT"):
        monkeypatch.delenv(key, raising=False)
    config = tmp_path / "server.env"
    config.write_text(
        f"LIBRARY_ROOT={library}\nARCHIVE_ROOT={archive}\nLISTEN_HOST=192.0.2.10\n",
        encoding="utf-8",
    )
    database = tmp_path / "server.sqlite"
    arguments = ["serve", "--database", str(database), "--env-file", str(config)]
    captured: list[dict] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: captured.append(kwargs))
    refused = runner.invoke(app, arguments)
    assert refused.exit_code != 0
    assert "VPN_HOST" in refused.output
    assert not database.exists()
    assert captured == []
    monkeypatch.setenv("LISTEN_HOST", "127.0.0.1")
    monkeypatch.setenv("LISTEN_PORT", "8099")
    started = runner.invoke(app, arguments)
    assert started.exit_code == 0, started.output
    assert captured == [{"host": "127.0.0.1", "port": 8099, "workers": 1, "proxy_headers": False}]
