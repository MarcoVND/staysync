from abc import ABC, abstractmethod
from datetime import datetime

from backend.domain.auth import LoginAttemptWindow
from backend.domain.enums import LoginScope
from backend.domain.hotels import HotelAccess, HotelProfile
from backend.domain.sessions import NewSession, Session
from backend.domain.users import NewUser, User


class UserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, normalized_email: str) -> User | None:
        """Find a user of the hotel set in the tenant context."""

    @abstractmethod
    async def find_hotel_access_by_email(self, normalized_email: str) -> HotelAccess | None:
        """Hotel that owns the email and its status, or None if the email is unknown.

        Not hotel-scoped: it is the lookup that tells which hotel to activate before logging in.
        """

    @abstractmethod
    async def add(self, new_user: NewUser) -> User:
        """Persist a user. Raises EmailAlreadyRegisteredError if the email is taken."""

    @abstractmethod
    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None: ...


class SessionRepository(ABC):
    """Sessions of one kind of user. Refresh tokens are stored only as hashes."""

    @abstractmethod
    async def add(self, new_session: NewSession) -> Session: ...

    @abstractmethod
    async def get_by_id(self, session_id: int) -> Session | None: ...

    @abstractmethod
    async def rotate_refresh_token(
        self, session_id: int, expected_hash: str, new_hash: str, activity_at: datetime
    ) -> bool:
        """Replace the stored refresh token hash if it still is `expected_hash` and the session is open.

        False means somebody else rotated or revoked it first (a reused or concurrent token).
        """

    @abstractmethod
    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None: ...

    @abstractmethod
    async def revoke(self, session_id: int, revoked_at: datetime) -> None: ...

    @abstractmethod
    async def revoke_all_for_owner(self, owner_id: int, revoked_at: datetime) -> int:
        """Close every open session of the user; returns how many were open."""


class UserSessionRepository(SessionRepository):
    """Sessions of hotel users: only those of the hotel set in the tenant context are visible."""


class PlatformSessionRepository(SessionRepository):
    """Sessions of the StaySync team (`platform_sessions`)."""


class HotelProfileReader(ABC):
    @abstractmethod
    async def get_current(self) -> HotelProfile | None:
        """Profile of the hotel set in the tenant context, or None if there is none."""


class LoginAttemptRepository(ABC):
    """Failed logins, shared by every API process (PostgreSQL). Not scoped to a hotel."""

    @abstractmethod
    async def window(
        self, scope: LoginScope, email: str, ip_address: str | None, since: datetime
    ) -> LoginAttemptWindow:
        """Failed attempts of the (scope, email, IP) key made after `since`."""

    @abstractmethod
    async def record_failure(
        self,
        scope: LoginScope,
        email: str,
        ip_address: str | None,
        attempted_at: datetime,
        purge_before: datetime,
    ) -> None:
        """Store a failed attempt and delete every attempt, of any key, older than `purge_before`."""

    @abstractmethod
    async def clear(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        """Forget the attempts of the key (after a successful login)."""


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
