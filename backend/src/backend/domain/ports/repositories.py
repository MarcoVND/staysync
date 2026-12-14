from abc import ABC, abstractmethod
from datetime import datetime

from backend.domain.sessions import NewUserSession, UserSession
from backend.domain.users import NewUser, User


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, normalized_email: str) -> User | None: ...

    @abstractmethod
    async def add(self, new_user: NewUser) -> User:
        """Persist a user. Raises EmailAlreadyRegisteredError if the email is taken."""

    @abstractmethod
    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None: ...


class UserSessionRepository(ABC):
    @abstractmethod
    async def add(self, new_session: NewUserSession) -> UserSession: ...

    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> UserSession | None: ...

    @abstractmethod
    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None: ...

    @abstractmethod
    async def revoke(self, session_id: int, revoked_at: datetime) -> None: ...
