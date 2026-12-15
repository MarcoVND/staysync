from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

# Support tokens open a hotel for the StaySync team: they must stay short lived.
SUPPORT_TOKEN_MAX_LIFETIME = timedelta(minutes=60)


class TokenType(StrEnum):
    """Each type is signed with its own secret and carries its own audience: never interchangeable."""

    HOTEL_ACCESS = "hotel_access"
    HOTEL_REFRESH = "hotel_refresh"
    PLATFORM_ACCESS = "platform_access"
    PLATFORM_REFRESH = "platform_refresh"
    SUPPORT_ACCESS = "support_access"

    @property
    def belongs_to_hotel(self) -> bool:
        """Hotel and support tokens name the hotel they act on (`hid`); platform tokens do not."""
        return self not in {TokenType.PLATFORM_ACCESS, TokenType.PLATFORM_REFRESH}


@dataclass(frozen=True, slots=True)
class TokenClaims:
    token_type: TokenType
    user_id: int
    session_id: int
    hotel_id: int | None
    role: str
    issued_at: datetime
    expires_at: datetime
    token_id: str
    read_only: bool = False


@dataclass(frozen=True, slots=True)
class IssuedToken:
    value: str
    expires_at: datetime
