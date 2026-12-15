from dataclasses import replace
from datetime import UTC, datetime, timedelta

from backend.domain.errors import EmailAlreadyRegisteredError
from backend.domain.ports import (
    Clock,
    PasswordHasher,
    SessionTokenService,
    TenantContext,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.sessions import NewUserSession, UserSession
from backend.domain.users import NewUser, User

DEFAULT_HOTEL_ID = 1


class FakeClock(Clock):
    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 8, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakePasswordHasher(PasswordHasher):
    """Reversible fake: never use outside tests. Counts verifications to check timing protection."""

    def __init__(self) -> None:
        self.verify_calls: list[str] = []

    def hash(self, password: str) -> str:
        return f"hashed:{password}"

    def verify(self, password: str, password_hash: str) -> bool:
        self.verify_calls.append(password_hash)
        return password_hash == self.hash(password)


class FakeSessionTokenService(SessionTokenService):
    def __init__(self) -> None:
        self._counter = 0

    def generate(self) -> str:
        self._counter += 1
        return f"token-{self._counter}"

    def hash(self, token: str) -> str:
        return f"hash-of-{token}"


class FakeTenantContext(TenantContext):
    """Records the hotels activated, in order."""

    def __init__(self) -> None:
        self.activated_hotel_ids: list[int] = []

    async def activate(self, hotel_id: int) -> None:
        self.activated_hotel_ids.append(hotel_id)


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self.users: dict[int, User] = {}

    async def get_by_id(self, user_id: int) -> User | None:
        return self.users.get(user_id)

    async def get_by_email(self, normalized_email: str) -> User | None:
        return next((u for u in self.users.values() if u.email.lower() == normalized_email), None)

    async def find_hotel_id_by_email(self, normalized_email: str) -> int | None:
        user = await self.get_by_email(normalized_email)
        return user.hotel_id if user is not None else None

    async def add(self, new_user: NewUser) -> User:
        if await self.get_by_email(new_user.email) is not None:
            raise EmailAlreadyRegisteredError
        user = User(
            id=len(self.users) + 1,
            hotel_id=DEFAULT_HOTEL_ID,
            full_name=new_user.full_name,
            email=new_user.email,
            password_hash=new_user.password_hash,
            role=new_user.role,
            location_id=new_user.location_id,
            is_active=True,
        )
        self.users[user.id] = user
        return user

    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None:
        self.users[user_id] = replace(self.users[user_id], last_login_at=logged_in_at)

    def deactivate(self, user_id: int) -> None:
        self.users[user_id] = replace(self.users[user_id], is_active=False)


class InMemoryUserSessionRepository(UserSessionRepository):
    def __init__(self) -> None:
        self.sessions: dict[int, UserSession] = {}

    async def add(self, new_session: NewUserSession) -> UserSession:
        session = UserSession(
            id=len(self.sessions) + 1,
            user_id=new_session.user_id,
            token_hash=new_session.token_hash,
            created_at=new_session.created_at,
            last_activity_at=new_session.created_at,
            expires_at=new_session.expires_at,
            user_agent=new_session.user_agent,
            ip_address=new_session.ip_address,
        )
        self.sessions[session.id] = session
        return session

    async def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        return next((s for s in self.sessions.values() if s.token_hash == token_hash), None)

    async def find_hotel_id_by_token_hash(self, token_hash: str) -> int | None:
        session = await self.get_by_token_hash(token_hash)
        return DEFAULT_HOTEL_ID if session is not None else None

    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None:
        self.sessions[session_id] = replace(self.sessions[session_id], last_activity_at=activity_at)

    async def revoke(self, session_id: int, revoked_at: datetime) -> None:
        self.sessions[session_id] = replace(self.sessions[session_id], revoked_at=revoked_at)
