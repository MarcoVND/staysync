from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import AuthTokenPurpose


@dataclass(frozen=True, slots=True)
class AuthToken:
    """A stored single-use link, found by the hash of the token it was sent as."""

    id: int
    user_id: int
    purpose: AuthTokenPurpose
    expires_at: datetime
    used_at: datetime | None

    def is_usable_at(self, moment: datetime) -> bool:
        return self.used_at is None and moment < self.expires_at


@dataclass(frozen=True, slots=True)
class NewAuthToken:
    """A single-use link sent by email. Only the hash of the token is stored, never the token."""

    user_id: int
    purpose: AuthTokenPurpose
    token_hash: str
    expires_at: datetime
