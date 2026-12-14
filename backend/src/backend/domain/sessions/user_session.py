from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class NewUserSession:
    user_id: int
    token_hash: str
    created_at: datetime
    expires_at: datetime
    user_agent: str | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class UserSession:
    id: int
    user_id: int
    token_hash: str
    created_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    user_agent: str | None = None
    ip_address: str | None = None

    def is_active_at(self, now: datetime, idle_timeout: timedelta) -> bool:
        """A session is usable if it is not revoked, not idle for too long and not past its absolute expiry."""
        if self.revoked_at is not None:
            return False
        if now >= self.expires_at:
            return False
        return now - self.last_activity_at < idle_timeout
