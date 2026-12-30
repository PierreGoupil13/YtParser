"""Pure validation for the server configuration."""

from collections.abc import Mapping
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv6Address, ip_address
from pathlib import Path
from typing import Any

DEFAULT_ARCHIVE_TTL_DAYS = 7
DEFAULT_SESSION_TTL_HOURS = 168
DEFAULT_LISTEN_HOST = "127.0.0.1"
DEFAULT_LISTEN_PORT = 8000
KNOWN_SERVER_KEYS = (
    "LIBRARY_ROOT",
    "ARCHIVE_ROOT",
    "ARCHIVE_TTL_DAYS",
    "SESSION_TTL_HOURS",
    "TRUSTED_PROXIES",
    "LISTEN_HOST",
    "VPN_HOST",
    "LISTEN_PORT",
)


class ServerConfigError(ValueError):
    """The server configuration is invalid."""


@dataclass(frozen=True, slots=True)
class ServerConfig:
    library_root: Path
    archive_root: Path
    archive_ttl_days: int = DEFAULT_ARCHIVE_TTL_DAYS
    session_ttl_hours: int = DEFAULT_SESSION_TTL_HOURS
    trusted_proxies: tuple[str, ...] = ()
    listen_host: str = DEFAULT_LISTEN_HOST
    listen_port: int = DEFAULT_LISTEN_PORT
    vpn_host: str | None = None


def parse_positive_integer(name: str, value: Any, default: int) -> int:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        raise ServerConfigError(f"{name} must be an integer.")
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        raise ServerConfigError(f"{name} must be an integer.") from None
    if isinstance(value, float) or str(value).strip() != str(parsed):
        raise ServerConfigError(f"{name} must be an integer.")
    if parsed <= 0:
        raise ServerConfigError(f"{name} must be strictly positive.")
    return parsed


def parse_server_config(data: Mapping[str, Any]) -> ServerConfig:
    """Validate server settings that do not require filesystem access."""
    unknown = sorted(set(data) - set(KNOWN_SERVER_KEYS))
    if unknown:
        raise ServerConfigError(
            f"Unknown setting(s): {', '.join(unknown)}. Known: {', '.join(KNOWN_SERVER_KEYS)}."
        )

    for name in ("LIBRARY_ROOT", "ARCHIVE_ROOT"):
        value = data.get(name)
        if not isinstance(value, (str, Path)) or not str(value).strip():
            raise ServerConfigError(f"{name} must be a non-empty path.")

    archive_ttl = parse_positive_integer(
        "ARCHIVE_TTL_DAYS",
        data.get("ARCHIVE_TTL_DAYS"),
        DEFAULT_ARCHIVE_TTL_DAYS,
    )
    session_ttl = parse_positive_integer(
        "SESSION_TTL_HOURS",
        data.get("SESSION_TTL_HOURS"),
        DEFAULT_SESSION_TTL_HOURS,
    )

    listen_host = str(data.get("LISTEN_HOST", DEFAULT_LISTEN_HOST)).strip()
    try:
        IPv4Address(listen_host)
    except ValueError:
        try:
            IPv6Address(listen_host)
        except ValueError:
            raise ServerConfigError("LISTEN_HOST must be an IP address.") from None

    listen_port = parse_positive_integer(
        "LISTEN_PORT",
        data.get("LISTEN_PORT"),
        DEFAULT_LISTEN_PORT,
    )
    if listen_port > 65535:
        raise ServerConfigError("LISTEN_PORT must be between 1 and 65535.")

    vpn_host = None
    if raw_vpn := str(data.get("VPN_HOST") or "").strip():
        try:
            vpn_address = ip_address(raw_vpn)
        except ValueError:
            raise ServerConfigError("VPN_HOST doit être une adresse IP.") from None
        if vpn_address.is_unspecified or vpn_address.is_multicast:
            raise ServerConfigError("VPN_HOST doit être une adresse IP précise.")
        vpn_host = str(vpn_address)

    trusted: list[str] = []
    raw_trusted = data.get("TRUSTED_PROXIES", "")
    if raw_trusted:
        for item in str(raw_trusted).split(","):
            address = item.strip()
            if not address:
                continue
            try:
                IPv4Address(address)
            except ValueError:
                try:
                    IPv6Address(address)
                except ValueError:
                    raise ServerConfigError(
                        f"TRUSTED_PROXIES contains an invalid address: {address!r}."
                    ) from None
            trusted.append(address)

    return ServerConfig(
        library_root=Path(str(data["LIBRARY_ROOT"])).expanduser(),
        archive_root=Path(str(data["ARCHIVE_ROOT"])).expanduser(),
        archive_ttl_days=archive_ttl,
        session_ttl_hours=session_ttl,
        trusted_proxies=tuple(trusted),
        listen_host=listen_host,
        listen_port=listen_port,
        vpn_host=vpn_host,
    )
