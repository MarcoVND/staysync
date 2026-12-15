import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class SessionPolicy:
    """How long a kind of session (hotel app or admin panel) may live."""

    idle_timeout: timedelta
    max_lifetime: timedelta
    access_token_lifetime: timedelta


@dataclass(frozen=True, slots=True)
class NewSession:
    owner_id: int
    refresh_token_hash: str
    created_at: datetime
    expires_at: datetime
    user_agent: str | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class Session:
    """A login of a hotel user or of a StaySync team member (`owner_id` is that user's id)."""

    id: int
    owner_id: int
    refresh_token_hash: str
    created_at: datetime
    last_activity_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    user_agent: str | None = None
    ip_address: str | None = None

    def is_active_at(self, now: datetime, idle_timeout: timedelta) -> bool:
        """Usable if not revoked, not idle for too long and not past its absolute expiry."""
        if self.revoked_at is not None:
            return False
        if now >= self.expires_at:
            return False
        return now - self.last_activity_at < idle_timeout

    def has_refresh_token_hash(self, refresh_token_hash: str) -> bool:
        """True if the hash is the one of the CURRENT refresh token (constant time comparison)."""
        return hmac.compare_digest(self.refresh_token_hash, refresh_token_hash)
