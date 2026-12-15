import ipaddress
from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.application.auth import (
    AuthenticatedSession,
    AuthenticateSession,
    GetCurrentUser,
    LoginUser,
    LogoutUser,
    ResolveSessionHotel,
)
from backend.application.health import CheckHealth
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.audit import AuditActor
from backend.domain.errors import InvalidSessionError, ModuleAccessDeniedError
from backend.domain.ports import (
    AuditLog,
    Clock,
    DatabaseHealthCheck,
    PasswordHasher,
    SessionTokenService,
    TenantContext,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.users import User
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import Settings, get_settings
from backend.infrastructure.database.audit import SqlAlchemyAuditLog
from backend.infrastructure.database.engine import (
    create_app_session_factory,
    create_platform_session_factory,
)
from backend.infrastructure.database.health import SqlAlchemyDatabaseHealthCheck
from backend.infrastructure.database.repositories import (
    SqlAlchemyUserRepository,
    SqlAlchemyUserSessionRepository,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.security import PwdlibPasswordHasher, Sha256SessionTokenService
from backend.infrastructure.version import get_application_version

MAX_USER_AGENT_LENGTH = 255

bearer_scheme = HTTPBearer(auto_error=False)


# --- Infrastructure providers (tests override these through app.dependency_overrides) ---


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Pool of the hotels API: role `staysync_app` (row-level security applies)."""
    return create_app_session_factory(get_settings())


@lru_cache
def get_platform_session_factory() -> async_sessionmaker[AsyncSession]:
    """Pool of the StaySync admin panel: role `staysync_platform`. No route uses it yet."""
    return create_platform_session_factory(get_settings())


def get_clock() -> Clock:
    return SystemClock()


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return PwdlibPasswordHasher()


@lru_cache
def get_session_token_service() -> SessionTokenService:
    return Sha256SessionTokenService()


@lru_cache
def get_dummy_password_hash() -> str:
    return get_password_hasher().hash("staysync-dummy-password")


async def get_db_session(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> AsyncIterator[AsyncSession]:
    """One transaction per request: committed on success, rolled back if anything is raised."""
    async with session_factory() as session, session.begin():
        yield session


# "function" scope closes the transaction before the response is sent, so a client
# never receives a response for work that is not committed yet.
DbSession = Annotated[AsyncSession, Depends(get_db_session, scope="function")]


def get_user_repository(session: DbSession) -> UserRepository:
    return SqlAlchemyUserRepository(session)


def get_user_session_repository(session: DbSession) -> UserSessionRepository:
    return SqlAlchemyUserSessionRepository(session)


def get_tenant_context(session: DbSession) -> TenantContext:
    return PostgresTenantContext(session)


def get_database_health_check(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> DatabaseHealthCheck:
    return SqlAlchemyDatabaseHealthCheck(session_factory)


# --- Use case builders ---


def get_check_health(
    database_health_check: Annotated[DatabaseHealthCheck, Depends(get_database_health_check)],
) -> CheckHealth:
    return CheckHealth(database_health_check, get_application_version())


def get_login_user(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    token_service: Annotated[SessionTokenService, Depends(get_session_token_service)],
    clock: Annotated[Clock, Depends(get_clock)],
    dummy_password_hash: Annotated[str, Depends(get_dummy_password_hash)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginUser:
    return LoginUser(
        users,
        sessions,
        tenant_context,
        password_hasher,
        token_service,
        clock,
        settings.session_max_lifetime,
        dummy_password_hash,
    )


def get_authenticate_session(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    token_service: Annotated[SessionTokenService, Depends(get_session_token_service)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticateSession:
    return AuthenticateSession(users, sessions, token_service, clock, settings.session_idle_timeout)


def get_logout_user(
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> LogoutUser:
    return LogoutUser(sessions, clock)


def get_current_user_reader() -> GetCurrentUser:
    return GetCurrentUser()


# --- Hotel scope (tenant context) ---


@dataclass(frozen=True, slots=True)
class HotelScope:
    """The hotel the current request (transaction) is scoped to."""

    hotel_id: int


def get_resolve_session_hotel(
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    token_service: Annotated[SessionTokenService, Depends(get_session_token_service)],
) -> ResolveSessionHotel:
    return ResolveSessionHotel(sessions, token_service)


async def get_hotel_scope(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    resolve_session_hotel: Annotated[ResolveSessionHotel, Depends(get_resolve_session_hotel)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> HotelScope:
    """Single place that sets `app.hotel_id` for a request, before any hotel-scoped query.

    EXTENSION POINT (support sessions): a support token will not belong to a hotel user session;
    resolve its hotel here (by token kind) and activate it the same way, so every route keeps
    working unchanged. Nothing else may call `TenantContext.activate` for a request.
    """
    if credentials is None:
        raise InvalidSessionError
    hotel_id = await resolve_session_hotel.execute(credentials.credentials)
    await tenant_context.activate(hotel_id)
    return HotelScope(hotel_id)


# --- Authentication and authorization ---


async def get_authenticated_session(
    _scope: Annotated[HotelScope, Depends(get_hotel_scope)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    authenticate_session: Annotated[AuthenticateSession, Depends(get_authenticate_session)],
) -> AuthenticatedSession:
    if credentials is None:
        raise InvalidSessionError
    return await authenticate_session.execute(credentials.credentials)


async def get_hotel_scoped_session(
    _authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
    session: DbSession,
) -> AsyncSession:
    """The request's transaction, already scoped to the hotel of an authenticated user.

    Repositories of hotel data must be built from this session (`HotelScopedSession`): row-level
    security and the `hotel_id` column default do the filtering, never a hand written WHERE.
    """
    return session


HotelScopedSession = Annotated[AsyncSession, Depends(get_hotel_scoped_session, scope="function")]


async def get_current_user(
    authenticated: Annotated[AuthenticatedSession, Depends(get_authenticated_session)],
) -> User:
    return authenticated.user


def require_module(module: Module) -> Callable[..., Coroutine[Any, Any, User]]:
    """Dependency factory: 401 without a valid session, 403 if the user's role lacks the module."""

    async def check_module_access(user: Annotated[User, Depends(get_current_user)]) -> User:
        if not ROLE_ACCESS[user.role].allows(module):
            raise ModuleAccessDeniedError
        return user

    return check_module_access


# --- Request metadata ---


def get_client_ip(request: Request) -> str | None:
    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None


def get_user_agent(request: Request) -> str | None:
    user_agent = request.headers.get("user-agent")
    return user_agent[:MAX_USER_AGENT_LENGTH] if user_agent else None


@dataclass(frozen=True, slots=True)
class RequestContext:
    """Who is acting and from where: what every audited use case receives explicitly."""

    actor: AuditActor
    ip_address: str | None


async def get_request_context(
    user: Annotated[User, Depends(get_current_user)],
    ip_address: Annotated[str | None, Depends(get_client_ip)],
) -> RequestContext:
    return RequestContext(AuditActor.hotel_user(user.id), ip_address)


async def get_audit_log(session: HotelScopedSession) -> AuditLog:
    """Audit log of the authenticated user's hotel, written in the request's own transaction."""
    return SqlAlchemyAuditLog(session)
