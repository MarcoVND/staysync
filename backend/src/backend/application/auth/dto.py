from dataclasses import dataclass

from backend.domain.access import Module
from backend.domain.sessions import UserSession
from backend.domain.users import User


@dataclass(frozen=True, slots=True)
class CurrentUserData:
    """A user together with what their role lets them see."""

    user: User
    home_module: Module
    modules: tuple[Module, ...]


@dataclass(frozen=True, slots=True)
class LoginCommand:
    email: str
    password: str
    user_agent: str | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class LoginResult:
    token: str
    current_user: CurrentUserData


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    user: User
    session: UserSession
