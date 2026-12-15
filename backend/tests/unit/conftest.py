from datetime import timedelta

import pytest

from backend.application.auth import (
    AuthenticateSession,
    CreateInitialManager,
    DecodeAccessToken,
    LoginAttemptLimiter,
    LoginUser,
    LogoutUser,
    RefreshSession,
)
from backend.application.sessions import RevokeAllSessions, SessionFamily, SessionLifecycle
from backend.domain.sessions import SessionPolicy
from backend.domain.tokens import TokenType
from backend.domain.users import NewUser, User, UserRole
from backend.infrastructure.security import JwtTokenService, Sha256TokenHasher, TokenSecrets
from tests.conftest import (
    TEST_HOTEL_TOKEN_SECRET,
    TEST_PLATFORM_TOKEN_SECRET,
    TEST_SUPPORT_TOKEN_SECRET,
)
from tests.unit.fakes import (
    FakeClock,
    FakeHotelProfileReader,
    FakePasswordHasher,
    FakeTenantContext,
    InMemoryLoginAttemptRepository,
    InMemoryPlatformSessionRepository,
    InMemoryUserRepository,
    InMemoryUserSessionRepository,
)

HOTEL_POLICY = SessionPolicy(
    idle_timeout=timedelta(hours=8),
    max_lifetime=timedelta(hours=12),
    access_token_lifetime=timedelta(minutes=15),
)
PLATFORM_POLICY = SessionPolicy(
    idle_timeout=timedelta(minutes=30),
    max_lifetime=timedelta(hours=12),
    access_token_lifetime=timedelta(minutes=15),
)
PASSWORD = "Secreta123"
MAX_ATTEMPTS = 5
ATTEMPT_WINDOW = timedelta(minutes=15)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def hasher() -> FakePasswordHasher:
    return FakePasswordHasher()


@pytest.fixture
def token_service(clock) -> JwtTokenService:
    secrets = TokenSecrets(
        TEST_HOTEL_TOKEN_SECRET, TEST_PLATFORM_TOKEN_SECRET, TEST_SUPPORT_TOKEN_SECRET
    )
    return JwtTokenService(secrets, clock)


@pytest.fixture
def token_hasher() -> Sha256TokenHasher:
    return Sha256TokenHasher()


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
def platform_sessions() -> InMemoryPlatformSessionRepository:
    return InMemoryPlatformSessionRepository()


@pytest.fixture
def hotels() -> FakeHotelProfileReader:
    return FakeHotelProfileReader()


@pytest.fixture
def login_attempts() -> InMemoryLoginAttemptRepository:
    return InMemoryLoginAttemptRepository()


@pytest.fixture
async def manager(users: InMemoryUserRepository, hasher: FakePasswordHasher) -> User:
    return await users.add(
        NewUser("Ana López", "ana@hotel.mx", hasher.hash(PASSWORD), UserRole.MANAGER)
    )


@pytest.fixture
def lifecycle(sessions, token_service, token_hasher, clock) -> SessionLifecycle:
    family = SessionFamily(TokenType.HOTEL_ACCESS, TokenType.HOTEL_REFRESH, HOTEL_POLICY)
    return SessionLifecycle(sessions, token_service, token_hasher, clock, family)


@pytest.fixture
def platform_lifecycle(platform_sessions, token_service, token_hasher, clock) -> SessionLifecycle:
    family = SessionFamily(TokenType.PLATFORM_ACCESS, TokenType.PLATFORM_REFRESH, PLATFORM_POLICY)
    return SessionLifecycle(platform_sessions, token_service, token_hasher, clock, family)


@pytest.fixture
def limiter(login_attempts, clock) -> LoginAttemptLimiter:
    return LoginAttemptLimiter(login_attempts, clock, MAX_ATTEMPTS, ATTEMPT_WINDOW)


@pytest.fixture
def login_user(users, hotels, lifecycle, tenant_context, hasher, limiter, clock) -> LoginUser:
    return LoginUser(
        users, hotels, lifecycle, tenant_context, hasher, limiter, clock, hasher.hash("dummy")
    )


@pytest.fixture
def refresh_session(users, hotels, lifecycle, tenant_context) -> RefreshSession:
    return RefreshSession(users, hotels, lifecycle, tenant_context)


@pytest.fixture
def authenticate_session(users, hotels, lifecycle) -> AuthenticateSession:
    return AuthenticateSession(users, hotels, lifecycle)


@pytest.fixture
def decode_access_token(lifecycle) -> DecodeAccessToken:
    return DecodeAccessToken(lifecycle)


@pytest.fixture
def logout_user(lifecycle) -> LogoutUser:
    return LogoutUser(lifecycle)


@pytest.fixture
def revoke_all_sessions(sessions, clock) -> RevokeAllSessions:
    return RevokeAllSessions(sessions, clock)


@pytest.fixture
def create_initial_manager(users, hasher) -> CreateInitialManager:
    return CreateInitialManager(users, hasher)
