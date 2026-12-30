from pathlib import Path

import pytest

from ytparser.adapters import server_config_adapter
from ytparser.adapters.server_config_adapter import load_server_config
from ytparser.core.server_config import ServerConfigError


def test_missing_root_is_rejected(tmp_path: Path) -> None:
    library = tmp_path / "missing-library"
    archive = tmp_path / "archive"
    archive.mkdir()
    with pytest.raises(ServerConfigError, match="LIBRARY_ROOT"):
        load_server_config(
            tmp_path / "missing.env",
            {
                "LIBRARY_ROOT": str(library),
                "ARCHIVE_ROOT": str(archive),
            },
        )


def test_identical_roots_are_rejected(tmp_path: Path) -> None:
    with pytest.raises(ServerConfigError, match="must be distinct"):
        load_server_config(
            tmp_path / "missing.env",
            {
                "LIBRARY_ROOT": str(tmp_path),
                "ARCHIVE_ROOT": str(tmp_path),
            },
        )


def test_non_writable_root_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    monkeypatch.setattr(server_config_adapter.os, "access", lambda _path, _mode: False)
    with pytest.raises(ServerConfigError, match="not writable"):
        load_server_config(
            tmp_path / "missing.env",
            {
                "LIBRARY_ROOT": str(library),
                "ARCHIVE_ROOT": str(archive),
            },
        )


def test_root_without_hardlinks_is_rejected_without_leaving_probe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    hardlink = Path.hardlink_to

    def reject_archive_links(destination: Path, source: Path) -> None:
        if destination.is_relative_to(archive):
            raise OSError("Liens indisponibles sur ce volume.")
        hardlink(destination, source)

    monkeypatch.setattr(Path, "hardlink_to", reject_archive_links)
    with pytest.raises(ServerConfigError, match="ARCHIVE_ROOT.*liens physiques"):
        load_server_config(
            tmp_path / "missing.env",
            {"LIBRARY_ROOT": str(library), "ARCHIVE_ROOT": str(archive)},
        )
    assert list(library.iterdir()) == []
    assert list(archive.iterdir()) == []


def test_reads_dotenv_defaults_and_environment_priority(tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    env_path = tmp_path / ".env"
    env_path.write_text(
        f"LIBRARY_ROOT={library}\n"
        f"ARCHIVE_ROOT={archive}\n"
        "ARCHIVE_TTL_DAYS=7\n"
        "SESSION_TTL_HOURS=168\n",
        encoding="utf-8",
    )

    config = load_server_config(
        env_path,
        {
            "ARCHIVE_TTL_DAYS": "14",
            "SESSION_TTL_HOURS": "24",
        },
    )
    assert config.library_root == library
    assert config.archive_root == archive
    assert config.archive_ttl_days == 14
    assert config.session_ttl_hours == 24


def test_reload_after_changed_values(tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    env_path = tmp_path / ".env"
    env_path.write_text(
        f"LIBRARY_ROOT={library}\nARCHIVE_ROOT={archive}\n",
        encoding="utf-8",
    )

    first = load_server_config(env_path)
    env_path.write_text(
        f"LIBRARY_ROOT={library}\n"
        f"ARCHIVE_ROOT={archive}\n"
        "ARCHIVE_TTL_DAYS=30\n"
        "SESSION_TTL_HOURS=12\n",
        encoding="utf-8",
    )
    second = load_server_config(env_path)

    assert first.archive_ttl_days == 7
    assert first.session_ttl_hours == 168
    assert second.archive_ttl_days == 30
    assert second.session_ttl_hours == 12


def test_http_wildcard_listen_is_rejected(tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    with pytest.raises(ServerConfigError, match="LISTEN_HOST.*VPN_HOST"):
        load_server_config(
            tmp_path / "missing.env",
            {
                "LIBRARY_ROOT": str(library),
                "ARCHIVE_ROOT": str(archive),
                "LISTEN_HOST": "0.0.0.0",
            },
        )


def test_http_non_loopback_needs_an_explicit_vpn_host(tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    env = {
        "LIBRARY_ROOT": str(library),
        "ARCHIVE_ROOT": str(archive),
        "LISTEN_HOST": "192.0.2.10",
    }
    with pytest.raises(ServerConfigError, match="LISTEN_HOST.*VPN_HOST"):
        load_server_config(tmp_path / "missing.env", env)
    config = load_server_config(tmp_path / "missing.env", env | {"VPN_HOST": "192.0.2.10"})
    assert config.listen_host == config.vpn_host


def test_trusted_proxies_defaults_empty_and_invalid_proxy_is_rejected(tmp_path: Path) -> None:
    library = tmp_path / "library"
    archive = tmp_path / "archive"
    library.mkdir()
    archive.mkdir()
    config = load_server_config(
        tmp_path / "missing.env",
        {
            "LIBRARY_ROOT": str(library),
            "ARCHIVE_ROOT": str(archive),
        },
    )
    assert config.trusted_proxies == ()

    with pytest.raises(ServerConfigError, match="invalid address"):
        load_server_config(
            tmp_path / "missing.env",
            {
                "LIBRARY_ROOT": str(library),
                "ARCHIVE_ROOT": str(archive),
                "TRUSTED_PROXIES": "not-an-ip",
            },
        )
