from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

# Support tokens open a hotel for the StaySync team: they must stay short lived.
SUPPORT_TOKEN_MAX_LIFETIME = timedelta(minutes=60)
# Between the password and the second factor of the admin panel (HU-34).
MFA_CHALLENGE_LIFETIME = timedelta(minutes=5)
# Long enough to install an authenticator app and scan the code.
MFA_SETUP_LIFETIME = timedelta(minutes=15)
# `sid` of the tokens issued before any session exists.
NO_SESSION_ID = 0


class TokenType(StrEnum):
    """Each type is signed with its own secret and carries its own audience: never interchangeable."""

    HOTEL_ACCESS = "hotel_access"
    HOTEL_REFRESH = "hotel_refresh"
    PLATFORM_ACCESS = "platform_access"
    PLATFORM_REFRESH = "platform_refresh"
    # The password was right: they only allow finishing the login (send the code, or set the factor up).
    PLATFORM_MFA_CHALLENGE = "platform_mfa_challenge"
    PLATFORM_MFA_SETUP = "platform_mfa_setup"
    SUPPORT_ACCESS = "support_access"

    @property
    def belongs_to_hotel(self) -> bool:
        """Hotel and support tokens name the hotel they act on (`hid`); platform tokens do not."""
        return not self.belongs_to_platform

    @property
    def belongs_to_platform(self) -> bool:
        return self in {
            TokenType.PLATFORM_ACCESS,
            TokenType.PLATFORM_REFRESH,
            TokenType.PLATFORM_MFA_CHALLENGE,
            TokenType.PLATFORM_MFA_SETUP,
        }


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
