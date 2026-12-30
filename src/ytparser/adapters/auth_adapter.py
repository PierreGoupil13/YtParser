"""In-memory sessions and generic account authentication."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe

from ytparser.adapters.persistence import Persistence
from ytparser.core.auth import verify_password


@dataclass(frozen=True, slots=True)
class SessionView:
    account_id: str
    identifier: str
    role: str
    expires_at: datetime


class SessionService:
    """Session state intentionally lost on server restart."""

    def __init__(self, persistence: Persistence, ttl_hours: int = 168) -> None:
        self.persistence = persistence
        self.ttl_hours = ttl_hours
        self._sessions: dict[str, tuple[str, datetime]] = {}

    def login(self, identifier: str, password: str) -> tuple[str, SessionView] | None:
        account = self.persistence.get_account_by_identifier(identifier)
        if (
            account is None
            or account.password_hash is None
            or self.persistence.account_is_deleting(account.id)
            or not verify_password(account.password_hash, password)
        ):
            return None
        token = token_urlsafe(32)
        expires_at = datetime.now(UTC) + timedelta(hours=self.ttl_hours)
        self._sessions[token] = (account.id, expires_at)
        return token, SessionView(
            account_id=account.id,
            identifier=account.identifier,
            role=account.role,
            expires_at=expires_at,
        )

    def get(self, token: str) -> SessionView | None:
        record = self._sessions.get(token)
        if record is None:
            return None
        account_id, expires_at = record
        if expires_at <= datetime.now(UTC):
            self._sessions.pop(token, None)
            return None
        account = self.persistence.get_account(account_id)
        if account is None or self.persistence.account_is_deleting(account_id):
            self._sessions.pop(token, None)
            return None
        expires_at = datetime.now(UTC) + timedelta(hours=self.ttl_hours)
        self._sessions[token] = (account_id, expires_at)
        return SessionView(
            account_id=account.id,
            identifier=account.identifier,
            role=account.role,
            expires_at=expires_at,
        )

    def logout(self, token: str) -> None:
        self._sessions.pop(token, None)

    def logout_all(self, account_id: str) -> None:
        for token, (session_account_id, _expires_at) in list(self._sessions.items()):
            if session_account_id == account_id:
                self._sessions.pop(token, None)


class LoginAttemptGuard:
    """Limit repeated login failures by network address."""

    def __init__(self, max_failures: int = 5, block_seconds: int = 300) -> None:
        self.max_failures = max_failures
        self.block_seconds = block_seconds
        self._failures: dict[str, int] = {}
        self._blocked_until: dict[str, datetime] = {}

    def remaining_seconds(self, address: str) -> int:
        blocked_until = self._blocked_until.get(address)
        if blocked_until is None:
            return 0
        remaining = int((blocked_until - datetime.now(UTC)).total_seconds())
        if remaining <= 0:
            self._blocked_until.pop(address, None)
            self._failures.pop(address, None)
            return 0
        return remaining

    def record_failure(self, address: str) -> int:
        failures = self._failures.get(address, 0) + 1
        self._failures[address] = failures
        if failures >= self.max_failures:
            self._blocked_until[address] = datetime.now(UTC) + timedelta(seconds=self.block_seconds)
        return failures

    def record_success(self, address: str) -> None:
        self._failures.pop(address, None)
        self._blocked_until.pop(address, None)
