"""Wiring of the StaySync admin panel (`/api/plataforma`): role `staysync_platform`, its own tokens.

It shares with the hotels API only what does not depend on who is asking (clock, hashers, settings).
Nothing here sets a hotel context.
"""

from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api.cookies import RefreshCookie, platform_refresh_cookie
from backend.api.dependencies import (
    bearer_scheme,
    get_client_ip,
    get_clock,
    get_dummy_password_hash,
    get_password_hasher,
    get_platform_session_factory,
    get_token_generator,
    get_token_hasher,
    get_token_service,
    get_user_agent,
)
from backend.application.auth import LoginAttemptLimiter, LogoutUser
from backend.application.platform_auth import (
    AuthenticatedPlatformSession,
    AuthenticatePlatformSession,
    LoginPlatformUser,
    MfaCodeVerifier,
    PlatformSessionOpener,
    RefreshPlatformSession,
    RequestOrigin,
    VerifyLoginCode,
)
from backend.application.platform_hotels import (
    ChangeHotelStatus,
    CreateHotelWithManager,
    GetHotelDetail,
    HotelDetailLoader,
    InviteManager,
    ListHotels,
    ManagerOnboarding,
    ResendManagerInvitation,
    UpdateHotel,
)
from backend.application.platform_mfa import (
    ActivateMfa,
    DisableMfa,
    MfaSetupAuthenticator,
    MfaSetupSubject,
    ResetMemberMfa,
    StartMfaSetup,
)
from backend.application.platform_passwords import PlatformAuthTokenResolver, SetPlatformPassword
from backend.application.sessions import RevokeAllSessions, SessionFamily, SessionLifecycle
from backend.application.users.account_setup_invitation import (
    AccountSetupInvitation,
    AccountSetupPolicy,
)
from backend.domain.access import PLATFORM_ROLE_ACCESS, PlatformModule
from backend.domain.errors import InvalidSessionError, ModuleAccessDeniedError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import (
    Clock,
    HotelManagerDirectory,
    PasswordHasher,
    PlatformAuditHistory,
    PlatformAuditLog,
    PlatformAuthTokenRepository,
    PlatformHotelRepository,
    PlatformSessionRepository,
    PlatformUserRepository,
    SecretCipher,
    TokenGenerator,
    TokenHasher,
    TokenService,
    TotpService,
)
from backend.domain.tokens import TokenType
from backend.infrastructure.config import Settings, get_settings
from backend.infrastructure.database.audit import SqlAlchemyAuditLog, SqlAlchemyPlatformAuditLog
from backend.infrastructure.database.auth_tokens import SqlAlchemyAuthTokenRepository
from backend.infrastructure.database.email_queue import SqlAlchemyEmailQueue
from backend.infrastructure.database.login_attempt_repository import (
    SqlAlchemyLoginAttemptRepository,
)
from backend.infrastructure.database.platform_auth_tokens import (
    SqlAlchemyPlatformAuthTokenRepository,
)
from backend.infrastructure.database.platform_hotels import (
    SqlAlchemyHotelManagerDirectory,
    SqlAlchemyPlatformAuditHistory,
    SqlAlchemyPlatformHotelRepository,
)
from backend.infrastructure.database.platform_user_repository import (
    SqlAlchemyPlatformUserRepository,
)
from backend.infrastructure.database.repositories import (
    SqlAlchemyHotelRepository,
    SqlAlchemyUserRepository,
)
from backend.infrastructure.database.session_repositories import (
    SqlAlchemyPlatformSessionRepository,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.security import FernetSecretCipher, PyotpTotpService

PlatformSessionFactory = Annotated[
    async_sessionmaker[AsyncSession], Depends(get_platform_session_factory)
]
ClockDependency = Annotated[Clock, Depends(get_clock)]
SettingsDependency = Annotated[Settings, Depends(get_settings)]
PasswordHasherDependency = Annotated[PasswordHasher, Depends(get_password_hasher)]
TokenHasherDependency = Annotated[TokenHasher, Depends(get_token_hasher)]
TokenServiceDependency = Annotated[TokenService, Depends(get_token_service)]


# --- Infrastructure ---


async def get_platform_db_session(
    session_factory: PlatformSessionFactory,
) -> AsyncIterator[AsyncSession]:
    """One transaction per request: committed on success, rolled back if anything is raised."""
    async with session_factory() as session, session.begin():
        yield session


PlatformDbSession = Annotated[AsyncSession, Depends(get_platform_db_session, scope="function")]


def get_platform_user_repository(session: PlatformDbSession) -> PlatformUserRepository:
    return SqlAlchemyPlatformUserRepository(session)


def get_platform_session_repository(session: PlatformDbSession) -> PlatformSessionRepository:
    return SqlAlchemyPlatformSessionRepository(session)


def get_platform_auth_token_repository(session: PlatformDbSession) -> PlatformAuthTokenRepository:
    return SqlAlchemyPlatformAuthTokenRepository(session)


def get_platform_audit_log(session: PlatformDbSession) -> PlatformAuditLog:
    return SqlAlchemyPlatformAuditLog(session)


def get_totp_service() -> TotpService:
    return PyotpTotpService()


@lru_cache
def get_secret_cipher() -> SecretCipher:
    return FernetSecretCipher(get_settings().require_totp_encryption_keys())


Users = Annotated[PlatformUserRepository, Depends(get_platform_user_repository)]
AuditLog = Annotated[PlatformAuditLog, Depends(get_platform_audit_log)]
AuthTokens = Annotated[PlatformAuthTokenRepository, Depends(get_platform_auth_token_repository)]


# --- Use cases ---


def get_platform_session_lifecycle(
    sessions: Annotated[PlatformSessionRepository, Depends(get_platform_session_repository)],
    token_service: TokenServiceDependency,
    token_hasher: TokenHasherDependency,
    clock: ClockDependency,
    settings: SettingsDependency,
) -> SessionLifecycle:
    family = SessionFamily(
        access_type=TokenType.PLATFORM_ACCESS,
        refresh_type=TokenType.PLATFORM_REFRESH,
        policy=settings.platform_session_policy,
    )
    return SessionLifecycle(sessions, token_service, token_hasher, clock, family)


Lifecycle = Annotated[SessionLifecycle, Depends(get_platform_session_lifecycle)]


def get_platform_login_attempt_limiter(
    session_factory: PlatformSessionFactory, clock: ClockDependency, settings: SettingsDependency
) -> LoginAttemptLimiter:
    # Own transactions: a failed login rolls the request back, but its attempt must stay.
    return LoginAttemptLimiter(
        SqlAlchemyLoginAttemptRepository(session_factory),
        clock,
        settings.login_max_attempts,
        settings.login_attempt_window,
    )


Limiter = Annotated[LoginAttemptLimiter, Depends(get_platform_login_attempt_limiter)]


def get_platform_session_opener(
    users: Users, lifecycle: Lifecycle, audit_log: AuditLog, clock: ClockDependency
) -> PlatformSessionOpener:
    return PlatformSessionOpener(users, lifecycle, audit_log, clock)


SessionOpener = Annotated[PlatformSessionOpener, Depends(get_platform_session_opener)]


def get_mfa_code_verifier(
    users: Users,
    totp: Annotated[TotpService, Depends(get_totp_service)],
    cipher: Annotated[SecretCipher, Depends(get_secret_cipher)],
    limiter: Limiter,
    clock: ClockDependency,
) -> MfaCodeVerifier:
    return MfaCodeVerifier(users, totp, cipher, limiter, clock)


Verifier = Annotated[MfaCodeVerifier, Depends(get_mfa_code_verifier)]


def get_login_platform_user(
    users: Users,
    session_opener: SessionOpener,
    token_service: TokenServiceDependency,
    password_hasher: PasswordHasherDependency,
    limiter: Limiter,
    clock: ClockDependency,
    dummy_password_hash: Annotated[str, Depends(get_dummy_password_hash)],
) -> LoginPlatformUser:
    return LoginPlatformUser(
        users, session_opener, token_service, password_hasher, limiter, clock, dummy_password_hash
    )


def get_verify_login_code(
    users: Users,
    token_service: TokenServiceDependency,
    verifier: Verifier,
    session_opener: SessionOpener,
) -> VerifyLoginCode:
    return VerifyLoginCode(users, token_service, verifier, session_opener)


def get_refresh_platform_session(users: Users, lifecycle: Lifecycle) -> RefreshPlatformSession:
    return RefreshPlatformSession(users, lifecycle)


def get_authenticate_platform_session(
    users: Users, lifecycle: Lifecycle
) -> AuthenticatePlatformSession:
    return AuthenticatePlatformSession(users, lifecycle)


def get_logout_platform_user(lifecycle: Lifecycle) -> LogoutUser:
    return LogoutUser(lifecycle)


def get_revoke_all_platform_sessions(
    sessions: Annotated[PlatformSessionRepository, Depends(get_platform_session_repository)],
    clock: ClockDependency,
) -> RevokeAllSessions:
    return RevokeAllSessions(sessions, clock)


RevokeSessions = Annotated[RevokeAllSessions, Depends(get_revoke_all_platform_sessions)]


def get_start_mfa_setup(
    users: Users,
    totp: Annotated[TotpService, Depends(get_totp_service)],
    cipher: Annotated[SecretCipher, Depends(get_secret_cipher)],
) -> StartMfaSetup:
    return StartMfaSetup(users, totp, cipher)


def get_activate_mfa(
    users: Users, verifier: Verifier, session_opener: SessionOpener, audit_log: AuditLog
) -> ActivateMfa:
    return ActivateMfa(users, verifier, session_opener, audit_log)


def get_disable_mfa(
    users: Users,
    verifier: Verifier,
    password_hasher: PasswordHasherDependency,
    audit_log: AuditLog,
) -> DisableMfa:
    return DisableMfa(users, verifier, password_hasher, audit_log)


def get_reset_member_mfa(
    users: Users, revoke_all_sessions: RevokeSessions, audit_log: AuditLog
) -> ResetMemberMfa:
    return ResetMemberMfa(users, revoke_all_sessions, audit_log)


def get_platform_auth_token_resolver(
    tokens: AuthTokens, users: Users, token_hasher: TokenHasherDependency, clock: ClockDependency
) -> PlatformAuthTokenResolver:
    return PlatformAuthTokenResolver(tokens, users, token_hasher, clock)


def get_set_platform_password(
    resolver: Annotated[PlatformAuthTokenResolver, Depends(get_platform_auth_token_resolver)],
    users: Users,
    tokens: AuthTokens,
    revoke_all_sessions: RevokeSessions,
    audit_log: AuditLog,
    password_hasher: PasswordHasherDependency,
    clock: ClockDependency,
) -> SetPlatformPassword:
    return SetPlatformPassword(
        resolver, users, tokens, revoke_all_sessions, audit_log, password_hasher, clock
    )


def get_platform_hotel_repository(session: PlatformDbSession) -> PlatformHotelRepository:
    return SqlAlchemyPlatformHotelRepository(session)


Hotels = Annotated[PlatformHotelRepository, Depends(get_platform_hotel_repository)]


def get_hotel_detail_loader(session: PlatformDbSession) -> HotelDetailLoader:
    managers: HotelManagerDirectory = SqlAlchemyHotelManagerDirectory(session)
    history: PlatformAuditHistory = SqlAlchemyPlatformAuditHistory(session)
    return HotelDetailLoader(managers, history)


DetailLoader = Annotated[HotelDetailLoader, Depends(get_hotel_detail_loader)]


def get_list_hotels(hotels: Hotels) -> ListHotels:
    return ListHotels(hotels)


def get_get_hotel_detail(hotels: Hotels, loader: DetailLoader) -> GetHotelDetail:
    return GetHotelDetail(hotels, loader)


def get_update_hotel(hotels: Hotels, audit_log: AuditLog, loader: DetailLoader) -> UpdateHotel:
    return UpdateHotel(hotels, audit_log, loader)


def get_change_hotel_status(
    hotels: Hotels, audit_log: AuditLog, loader: DetailLoader
) -> ChangeHotelStatus:
    return ChangeHotelStatus(hotels, audit_log, loader)


def get_platform_account_setup_invitation(
    session: PlatformDbSession,
    token_generator: Annotated[TokenGenerator, Depends(get_token_generator)],
    token_hasher: TokenHasherDependency,
    clock: ClockDependency,
    settings: SettingsDependency,
) -> AccountSetupInvitation:
    """On the request's transaction of `staysync_platform`, under the context of the hotel."""
    return AccountSetupInvitation(
        SqlAlchemyAuthTokenRepository(session),
        token_generator,
        token_hasher,
        SqlAlchemyEmailQueue(session),
        clock,
        AccountSetupPolicy(
            public_app_url=settings.require_public_app_url(),
            token_lifetime=settings.account_setup_token_lifetime,
        ),
    )


Invitation = Annotated[AccountSetupInvitation, Depends(get_platform_account_setup_invitation)]


def get_manager_onboarding(session: PlatformDbSession, invitation: Invitation) -> ManagerOnboarding:
    return ManagerOnboarding(
        PostgresTenantContext(session),
        SqlAlchemyUserRepository(session),
        invitation,
        SqlAlchemyAuditLog(session),
    )


Onboarding = Annotated[ManagerOnboarding, Depends(get_manager_onboarding)]


def get_create_hotel_with_manager(
    session: PlatformDbSession,
    hotels: Hotels,
    onboarding: Onboarding,
    audit_log: AuditLog,
    loader: DetailLoader,
) -> CreateHotelWithManager:
    """Everything on the request's transaction of `staysync_platform`: it is all or nothing."""
    return CreateHotelWithManager(
        hotels, SqlAlchemyHotelRepository(session), onboarding, audit_log, loader
    )


def get_invite_manager(
    hotels: Hotels, onboarding: Onboarding, audit_log: AuditLog, loader: DetailLoader
) -> InviteManager:
    return InviteManager(hotels, onboarding, audit_log, loader)


def get_resend_manager_invitation(
    session: PlatformDbSession,
    hotels: Hotels,
    invitation: Invitation,
    audit_log: AuditLog,
    loader: DetailLoader,
) -> ResendManagerInvitation:
    return ResendManagerInvitation(
        hotels,
        PostgresTenantContext(session),
        SqlAlchemyUserRepository(session),
        invitation,
        audit_log,
        SqlAlchemyAuditLog(session),
        loader,
    )


def get_platform_refresh_cookie(settings: SettingsDependency) -> RefreshCookie:
    return platform_refresh_cookie(settings.cookie_secure)


# --- Authentication and authorization ---


def get_request_origin(
    ip_address: Annotated[str | None, Depends(get_client_ip)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
) -> RequestOrigin:
    return RequestOrigin(ip_address, user_agent)


def get_platform_bearer_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> str:
    if credentials is None:
        raise InvalidSessionError
    return credentials.credentials


BearerToken = Annotated[str, Depends(get_platform_bearer_token)]


async def get_authenticated_platform_session(
    token: BearerToken,
    authenticate_session: Annotated[
        AuthenticatePlatformSession, Depends(get_authenticate_platform_session)
    ],
) -> AuthenticatedPlatformSession:
    return await authenticate_session.execute(token)


CurrentPlatformSession = Annotated[
    AuthenticatedPlatformSession, Depends(get_authenticated_platform_session)
]


@dataclass(frozen=True, slots=True)
class PlatformAccessGuard:
    """Route dependency: 401 without a session of the panel, 403 if the role lacks `module`.

    `module=None` means any member of the team (for routes about their own account, like `/me`).
    """

    module: PlatformModule | None

    async def __call__(self, authenticated: CurrentPlatformSession) -> PlatformUser:
        user = authenticated.user
        if self.module is not None and not PLATFORM_ROLE_ACCESS[user.role].allows(self.module):
            raise ModuleAccessDeniedError
        return user


def require_platform_module(module: PlatformModule) -> PlatformAccessGuard:
    return PlatformAccessGuard(module)


def require_platform_member() -> PlatformAccessGuard:
    return PlatformAccessGuard(None)


def get_mfa_setup_authenticator(
    users: Users,
    token_service: TokenServiceDependency,
    authenticate_session: Annotated[
        AuthenticatePlatformSession, Depends(get_authenticate_platform_session)
    ],
) -> MfaSetupAuthenticator:
    return MfaSetupAuthenticator(users, token_service, authenticate_session)


async def get_mfa_setup_subject(
    token: BearerToken,
    authenticator: Annotated[MfaSetupAuthenticator, Depends(get_mfa_setup_authenticator)],
) -> MfaSetupSubject:
    """Only for the two routes that set the factor up: they also accept the login's setup token."""
    return await authenticator.execute(token)
