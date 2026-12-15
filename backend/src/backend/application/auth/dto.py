from dataclasses import dataclass

from backend.application.sessions import IssuedTokens
from backend.domain.access import Module
from backend.domain.hotels import HotelProfile
from backend.domain.sessions import Session
from backend.domain.users import User


@dataclass(frozen=True, slots=True)
class CurrentUserData:
    """A user together with what their role lets them see and the hotel they belong to."""

    user: User
    hotel: HotelProfile
    home_module: Module
    modules: tuple[Module, ...]


@dataclass(frozen=True, slots=True)
class LoginCommand:
    email: str
    password: str
    user_agent: str | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class SessionResult:
    """What login and refresh hand to the client: the new tokens and who they belong to."""

    tokens: IssuedTokens
    current_user: CurrentUserData


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    user: User
    hotel: HotelProfile
    session: Session
