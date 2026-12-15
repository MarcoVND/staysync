from abc import ABC, abstractmethod
from datetime import datetime

from backend.domain.sessions import NewUserSession, UserSession
from backend.domain.users import NewUser, User


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, normalized_email: str) -> User | None:
        """Find a user of the hotel set in the tenant context."""

    @abstractmethod
    async def find_hotel_id_by_email(self, normalized_email: str) -> int | None:
        """Hotel that owns the email, or None if it is unknown or the hotel cannot log in.

        Not hotel-scoped: it is the lookup that tells which hotel to activate before logging in.
        """

    @abstractmethod
    async def add(self, new_user: NewUser) -> User:
        """Persist a user. Raises EmailAlreadyRegisteredError if the email is taken."""

    @abstractmethod
    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None: ...


class UserSessionRepository(ABC):
    @abstractmethod
    async def add(self, new_session: NewUserSession) -> UserSession: ...

    @abstractmethod
    async def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        """Find a session of the hotel set in the tenant context."""

    @abstractmethod
    async def find_hotel_id_by_token_hash(self, token_hash: str) -> int | None:
        """Hotel of the session, or None if the token is unknown.

        Not hotel-scoped: it is the lookup that tells which hotel to activate for a request.
        """

    @abstractmethod
    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None: ...

    @abstractmethod
    async def revoke(self, session_id: int, revoked_at: datetime) -> None: ...


class HotelRepository(ABC):
    @abstractmethod
    async def find_id_by_slug(self, slug: str) -> int | None: ...

    @abstractmethod
    async def provision(self, name: str, slug: str, timezone: str) -> int:
        """Create a hotel with its settings and extra charge catalog.

        Raises HotelSlugAlreadyExistsError if the slug is taken.
        """


class TenantContext(ABC):
    @abstractmethod
    async def activate(self, hotel_id: int) -> None:
        """Scope every following statement of the current transaction to one hotel."""
