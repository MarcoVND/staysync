from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import AuthTokenPurpose


@dataclass(frozen=True, slots=True)
class NewAuthToken:
    """A single-use link sent by email. Only the hash of the token is stored, never the token."""

    user_id: int
    purpose: AuthTokenPurpose
    token_hash: str
    expires_at: datetime
