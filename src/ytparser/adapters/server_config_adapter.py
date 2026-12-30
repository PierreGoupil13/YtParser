"""Load server settings from environment variables and a .env file."""

import os
import tempfile
from collections.abc import Mapping
from ipaddress import ip_address
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from ytparser.core.server_config import (
    KNOWN_SERVER_KEYS,
    ServerConfig,
    ServerConfigError,
    parse_server_config,
)


def server_config_values(
    env_path: Path,
    environment: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Merge environment variables over .env values; missing values stay unset."""
    file_values = dotenv_values(env_path) if env_path.is_file() else {}
    environment = os.environ if environment is None else environment
    values: dict[str, Any] = {
        key: file_values[key] for key in KNOWN_SERVER_KEYS if file_values.get(key) is not None
    }
    values.update({key: environment[key] for key in KNOWN_SERVER_KEYS if key in environment})
    return values


def load_server_config(
    env_path: Path,
    environment: Mapping[str, str] | None = None,
) -> ServerConfig:
    """Load and validate server settings and their filesystem roots."""
    config = parse_server_config(server_config_values(env_path, environment))
    _validate_roots(config.library_root, config.archive_root)
    _validate_http_listen_host(config.listen_host, config.vpn_host)
    return config


def _validate_roots(library_root: Path, archive_root: Path) -> None:
    for name, root in (
        ("LIBRARY_ROOT", library_root),
        ("ARCHIVE_ROOT", archive_root),
    ):
        if not root.is_absolute():
            raise ServerConfigError(f"{name} must be an absolute path.")
        if not root.exists():
            raise ServerConfigError(f"{name} does not exist: {root}")
        if not root.is_dir():
            raise ServerConfigError(f"{name} is not a directory: {root}")
        if not os.access(root, os.W_OK):
            raise ServerConfigError(f"{name} is not writable: {root}")
    if library_root.resolve(strict=False) == archive_root.resolve(strict=False):
        raise ServerConfigError("LIBRARY_ROOT and ARCHIVE_ROOT must be distinct.")
    for name, root in (("LIBRARY_ROOT", library_root), ("ARCHIVE_ROOT", archive_root)):
        try:
            with tempfile.TemporaryDirectory(prefix=".ytparser-", dir=root) as probe:
                source = Path(probe) / "source"
                source.touch()
                (source.parent / "link").hardlink_to(source)
        except OSError as error:
            raise ServerConfigError(
                f"{name} doit permettre la création de fichiers et de liens physiques."
            ) from error


def _validate_http_listen_host(host: str, vpn_host: str | None) -> None:
    address = ip_address(host)
    if not address.is_loopback and str(address) != vpn_host:
        raise ServerConfigError(
            "LISTEN_HOST must be a loopback address (127.0.0.1, ::1) or equal VPN_HOST."
        )
