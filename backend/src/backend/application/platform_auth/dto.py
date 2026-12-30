from dataclasses import dataclass
from datetime import timedelta

from backend.application.sessions import IssuedTokens
from backend.domain.access import PLATFORM_ROLE_ACCESS, PlatformModule
from backend.domain.platform_users import PlatformUser
from backend.domain.sessions import Session


@dataclass(frozen=True, slots=True)
class RequestOrigin:
    """Where a request comes from: kept in the session and in the audit log."""

    ip_address: str | None = None
    user_agent: str | None = None


@dataclass(frozen=True, slots=True)
class PlatformSessionResult:
    tokens: IssuedTokens
    user: PlatformUser
    idle_timeout: timedelta

    @property
    def modules(self) -> tuple[PlatformModule, ...]:
        return PLATFORM_ROLE_ACCESS[self.user.role].modules


@dataclass(frozen=True, slots=True)
class MfaCodeRequired:
    """The password was right; `token` only serves to send the 6-digit code."""

    token: str
    expires_in_seconds: int


@dataclass(frozen=True, slots=True)
class MfaSetupRequired:
    """A super admin without a second factor; `token` only serves to set it up."""

    token: str
    expires_in_seconds: int


PlatformLoginResult = PlatformSessionResult | MfaCodeRequired | MfaSetupRequired


@dataclass(frozen=True, slots=True)
class AuthenticatedPlatformSession:
    user: PlatformUser
    session: Session
