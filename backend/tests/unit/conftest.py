from datetime import timedelta

import pytest

from backend.application.auth import (
    AuthenticateSession,
    CreateInitialManager,
    LoginUser,
    LogoutUser,
    ResolveSessionHotel,
)
from backend.domain.users import NewUser, User, UserRole
from tests.unit.fakes import (
    FakeClock,
    FakePasswordHasher,
    FakeSessionTokenService,
    FakeTenantContext,
    InMemoryUserRepository,
    InMemoryUserSessionRepository,
)

IDLE_TIMEOUT = timedelta(minutes=30)
MAX_LIFETIME = timedelta(hours=12)
PASSWORD = "Secreta123"


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def hasher() -> FakePasswordHasher:
    return FakePasswordHasher()


@pytest.fixture
def token_service() -> FakeSessionTokenService:
    return FakeSessionTokenService()


@pytest.fixture
def tenant_context() -> FakeTenantContext:
    return FakeTenantContext()


@pytest.fixture
def users() -> InMemoryUserRepository:
    return InMemoryUserRepository()


@pytest.fixture
def sessions() -> InMemoryUserSessionRepository:
    return InMemoryUserSessionRepository()


@pytest.fixture
async def manager(users: InMemoryUserRepository, hasher: FakePasswordHasher) -> User:
    return await users.add(
        NewUser("Ana López", "ana@hotel.mx", hasher.hash(PASSWORD), UserRole.MANAGER)
    )


@pytest.fixture
def login_user(users, sessions, tenant_context, hasher, token_service, clock) -> LoginUser:
    return LoginUser(
        users,
        sessions,
        tenant_context,
        hasher,
        token_service,
        clock,
        MAX_LIFETIME,
        hasher.hash("dummy"),
    )


@pytest.fixture
def authenticate_session(users, sessions, token_service, clock) -> AuthenticateSession:
    return AuthenticateSession(users, sessions, token_service, clock, IDLE_TIMEOUT)


@pytest.fixture
def logout_user(sessions, clock) -> LogoutUser:
    return LogoutUser(sessions, clock)


@pytest.fixture
def create_initial_manager(users, hasher) -> CreateInitialManager:
    return CreateInitialManager(users, hasher)


@pytest.fixture
def resolve_session_hotel(sessions, token_service) -> ResolveSessionHotel:
    return ResolveSessionHotel(sessions, token_service)
