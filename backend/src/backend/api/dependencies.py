import ipaddress
from collections.abc import AsyncIterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api.cookies import RefreshCookie, hotel_refresh_cookie
from backend.application.auth import (
    AuthenticatedSession,
    AuthenticateSession,
    DecodeAccessToken,
    GetCurrentUser,
    LoginAttemptLimiter,
    LoginUser,
    LogoutUser,
    RefreshSession,
)
from backend.application.availability import (
    FindAvailableRooms,
    GetAvailabilityCalendar,
    HotelInventoryLoader,
)
from backend.application.cash import (
    CashShiftDetailLoader,
    CloseCashShift,
    GetCashShift,
    GetCurrentShift,
    ListCashCuts,
    OpenCashShift,
)
from backend.application.cleaning import (
    AssignCleaningTask,
    DirtyRoomNotifier,
    FinishCleaningTask,
    GetMyCleaningTask,
    ListCleaningStaff,
    ListCleaningTasks,
    ListMyCleaningTasks,
    ListPendingCleaningTasks,
    StartCleaningTask,
    TakeCleaningTask,
)
from backend.application.emails import GuestNotifier, ListReservationEmails
from backend.application.extra_charges import CreateExtraCharge, ListExtraCharges, UpdateExtraCharge
from backend.application.guests import (
    CreateGuest,
    GetGuest,
    SearchGuests,
    UpdateGuest,
)
from backend.application.health import CheckHealth
from backend.application.locations import CreateLocation, ListLocations, UpdateLocation
from backend.application.maintenance import (
    CloseReport,
    GetMaintenancePhoto,
    GetMaintenanceReport,
    ListMaintenanceReports,
    ManagerNotifier,
    ReportFailure,
    StagedMaintenancePhotos,
    StartRepair,
    StoreMaintenancePhoto,
)
from backend.application.notifications import (
    ListMyNotifications,
    MarkAllNotificationsRead,
    MarkNotificationRead,
)
from backend.application.panel import GetDailyPanel
from backend.application.passwords import (
    AuthTokenResolver,
    ChangePassword,
    DescribeAuthToken,
    PasswordResetPolicy,
    RequestPasswordReset,
    ResetPassword,
)
from backend.application.payments import (
    GetReceipt,
    MarkReceiptPrinted,
    RegisterPayment,
    SendReceiptByEmail,
)
from backend.application.policies import GetPolicies, UpdatePolicies
from backend.application.push import (
    DeliverPush,
    RegisterPushSubscription,
    RemovePushSubscription,
)
from backend.application.rates import QuoteStay
from backend.application.realtime import EventHub
from backend.application.reservations import (
    AddReservationCharge,
    CancelReservation,
    CheckInPlanner,
    CheckInReservation,
    CheckOutReservation,
    CreateReservation,
    GetAccountStatement,
    GetReschedulingWindow,
    GetReservation,
    ListReservationCharges,
    ListReservations,
    ListReservationStatusHistory,
    MarkReservationNoShow,
    ModifyReservation,
    QuoteCheckIn,
    QuoteReschedule,
    QuoteReservation,
    QuoteStayChange,
    RescheduleReservation,
    ReschedulingRule,
    ReschedulingWindows,
    ReservationPlanner,
    RollbackReservationStatus,
    StayChanger,
)
from backend.application.room_board import GetRoomBoard
from backend.application.room_types import CreateRoomType, ListRoomTypes, UpdateRoomType
from backend.application.rooms import CreateRoom, ListRooms, RoomFieldRules, UpdateRoom
from backend.application.seasons import (
    CreateSeason,
    ListSeasons,
    SeasonFieldRules,
    UpdateSeason,
)
from backend.application.sessions import RevokeAllSessions, SessionFamily, SessionLifecycle
from backend.application.users import (
    CreateUser,
    DeactivateUser,
    GetUser,
    ListUsers,
    ReactivateUser,
    ResendInvitation,
    UpdateUser,
    UserDetailLoader,
    UserFieldRules,
)
from backend.application.users.account_setup_invitation import (
    AccountSetupInvitation,
    AccountSetupPolicy,
)
from backend.domain.audit import AuditActor
from backend.domain.errors import InvalidSessionError
from backend.domain.ports import (
    AuditLog,
    AuthTokenRepository,
    CashShiftReader,
    CashShiftRepository,
    CheckInRepository,
    CheckOutRepository,
    CleaningProgressRepository,
    CleaningTaskReader,
    CleaningTaskRepository,
    Clock,
    DailyPanelReader,
    DatabaseHealthCheck,
    DocumentNumberGenerator,
    EmailLogReader,
    EmailQueue,
    ExtraChargeRepository,
    FileStorage,
    GuestRepository,
    HotelPoliciesRepository,
    HotelProfileReader,
    LocationRepository,
    LoginAttemptRepository,
    MaintenanceReportCatalog,
    MaintenanceReportReader,
    MaintenanceReportRepository,
    NotificationInbox,
    PasswordHasher,
    PaymentRepository,
    PhotoProcessor,
    PushNotifier,
    PushSender,
    PushSubscriptionRepository,
    RealtimeEventPublisher,
    ReservationChargeRepository,
    ReservationEmailContextReader,
    ReservationReader,
    ReservationRepository,
    RoomBoardReader,
    RoomBookingRepository,
    RoomRepository,
    RoomTypeRepository,
    SeasonRepository,
    StaffNotificationRepository,
    TenantContext,
    TokenGenerator,
    TokenHasher,
    TokenService,
    UserAuditTrail,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.tokens import TokenClaims, TokenType
from backend.domain.users import User
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import Settings, get_settings
from backend.infrastructure.database.audit import SqlAlchemyAuditLog, SqlAlchemyUserAuditTrail
from backend.infrastructure.database.auth_tokens import SqlAlchemyAuthTokenRepository
from backend.infrastructure.database.cash_shift_reader import SqlAlchemyCashShiftReader
from backend.infrastructure.database.cash_shift_repository import SqlAlchemyCashShiftRepository
from backend.infrastructure.database.check_in_repository import SqlAlchemyCheckInRepository
from backend.infrastructure.database.check_out_repository import SqlAlchemyCheckOutRepository
from backend.infrastructure.database.cleaning_progress_repository import (
    SqlAlchemyCleaningProgressRepository,
)
from backend.infrastructure.database.cleaning_task_reader import SqlAlchemyCleaningTaskReader
from backend.infrastructure.database.cleaning_task_repository import (
    SqlAlchemyCleaningTaskRepository,
)
from backend.infrastructure.database.daily_panel_reader import SqlAlchemyDailyPanelReader
from backend.infrastructure.database.document_number_generator import (
    SqlAlchemyDocumentNumberGenerator,
)
from backend.infrastructure.database.email_queue import SqlAlchemyEmailQueue
from backend.infrastructure.database.engine import (
    create_app_session_factory,
    create_platform_session_factory,
)
from backend.infrastructure.database.extra_charge_repository import (
    SqlAlchemyExtraChargeRepository,
)
from backend.infrastructure.database.guest_repository import SqlAlchemyGuestRepository
from backend.infrastructure.database.health import SqlAlchemyDatabaseHealthCheck
from backend.infrastructure.database.hotel_profile import SqlAlchemyHotelProfileReader
from backend.infrastructure.database.location_repository import SqlAlchemyLocationRepository
from backend.infrastructure.database.login_attempt_repository import (
    SqlAlchemyLoginAttemptRepository,
)
from backend.infrastructure.database.maintenance_report_reader import (
    SqlAlchemyMaintenanceReportReader,
)
from backend.infrastructure.database.maintenance_report_repository import (
    SqlAlchemyMaintenanceReportCatalog,
    SqlAlchemyMaintenanceReportRepository,
)
from backend.infrastructure.database.notification_inbox import SqlAlchemyNotificationInbox
from backend.infrastructure.database.payment_repository import SqlAlchemyPaymentRepository
from backend.infrastructure.database.policies_repository import (
    SqlAlchemyHotelPoliciesRepository,
)
from backend.infrastructure.database.push_subscription_repository import (
    SqlAlchemyPushDeliveryScopeFactory,
    SqlAlchemyPushSubscriptionRepository,
)
from backend.infrastructure.database.repositories import SqlAlchemyUserRepository
from backend.infrastructure.database.reservation_charge_repository import (
    SqlAlchemyReservationChargeRepository,
)
from backend.infrastructure.database.reservation_emails import (
    SqlAlchemyEmailLogReader,
    SqlAlchemyReservationEmailContextReader,
)
from backend.infrastructure.database.reservation_reader import SqlAlchemyReservationReader
from backend.infrastructure.database.reservation_repository import (
    SqlAlchemyReservationRepository,
)
from backend.infrastructure.database.room_board_reader import SqlAlchemyRoomBoardReader
from backend.infrastructure.database.room_booking_repository import (
    SqlAlchemyRoomBookingRepository,
)
from backend.infrastructure.database.room_repository import SqlAlchemyRoomRepository
from backend.infrastructure.database.room_type_repository import SqlAlchemyRoomTypeRepository
from backend.infrastructure.database.season_repository import SqlAlchemySeasonRepository
from backend.infrastructure.database.session_repositories import SqlAlchemyUserSessionRepository
from backend.infrastructure.database.staff_notification_repository import (
    SqlAlchemyStaffNotificationRepository,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.images import PillowPhotoProcessor
from backend.infrastructure.push import (
    BackgroundPushNotifier,
    BackgroundTasks,
    LoggingPushNotifier,
    build_push_sender,
)
from backend.infrastructure.realtime import PostgresRealtimeEventPublisher
from backend.infrastructure.security import (
    JwtTokenService,
    PwdlibPasswordHasher,
    SecretsTokenGenerator,
    Sha256TokenHasher,
)
from backend.infrastructure.storage import build_file_storage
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
    """Pool of the StaySync admin panel: role `staysync_platform` (`platform_dependencies.py`)."""
    return create_platform_session_factory(get_settings())


def get_clock() -> Clock:
    return SystemClock()


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return PwdlibPasswordHasher()


@lru_cache
def get_token_hasher() -> TokenHasher:
    return Sha256TokenHasher()


def get_token_service(
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenService:
    return JwtTokenService(settings.require_token_secrets(), clock)


@lru_cache
def get_token_generator() -> TokenGenerator:
    return SecretsTokenGenerator()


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


def get_document_number_generator(session: DbSession) -> DocumentNumberGenerator:
    return SqlAlchemyDocumentNumberGenerator(session)


def get_hotel_profile_reader(session: DbSession) -> HotelProfileReader:
    return SqlAlchemyHotelProfileReader(session)


def get_login_attempt_repository(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> LoginAttemptRepository:
    # Own transactions: a failed login rolls the request back, but its attempt must stay.
    return SqlAlchemyLoginAttemptRepository(session_factory)


def get_database_health_check(
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
) -> DatabaseHealthCheck:
    return SqlAlchemyDatabaseHealthCheck(session_factory)


# --- Use case builders ---


def get_check_health(
    database_health_check: Annotated[DatabaseHealthCheck, Depends(get_database_health_check)],
) -> CheckHealth:
    return CheckHealth(database_health_check, get_application_version())


def get_hotel_session_lifecycle(
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    token_service: Annotated[TokenService, Depends(get_token_service)],
    token_hasher: Annotated[TokenHasher, Depends(get_token_hasher)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionLifecycle:
    family = SessionFamily(
        access_type=TokenType.HOTEL_ACCESS,
        refresh_type=TokenType.HOTEL_REFRESH,
        policy=settings.hotel_session_policy,
    )
    return SessionLifecycle(sessions, token_service, token_hasher, clock, family)


def get_login_attempt_limiter(
    attempts: Annotated[LoginAttemptRepository, Depends(get_login_attempt_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LoginAttemptLimiter:
    return LoginAttemptLimiter(
        attempts, clock, settings.login_max_attempts, settings.login_attempt_window
    )


def get_login_user(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    lifecycle: Annotated[SessionLifecycle, Depends(get_hotel_session_lifecycle)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    limiter: Annotated[LoginAttemptLimiter, Depends(get_login_attempt_limiter)],
    clock: Annotated[Clock, Depends(get_clock)],
    dummy_password_hash: Annotated[str, Depends(get_dummy_password_hash)],
) -> LoginUser:
    return LoginUser(
        users,
        hotels,
        lifecycle,
        tenant_context,
        password_hasher,
        limiter,
        clock,
        dummy_password_hash,
    )


def get_refresh_session(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    lifecycle: Annotated[SessionLifecycle, Depends(get_hotel_session_lifecycle)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> RefreshSession:
    return RefreshSession(users, hotels, lifecycle, tenant_context)


def get_authenticate_session(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    lifecycle: Annotated[SessionLifecycle, Depends(get_hotel_session_lifecycle)],
) -> AuthenticateSession:
    return AuthenticateSession(users, hotels, lifecycle)


def get_logout_user(
    lifecycle: Annotated[SessionLifecycle, Depends(get_hotel_session_lifecycle)],
) -> LogoutUser:
    return LogoutUser(lifecycle)


def get_revoke_all_hotel_sessions(
    sessions: Annotated[UserSessionRepository, Depends(get_user_session_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> RevokeAllSessions:
    """For HU-02, HU-04, HU-05, HU-37 and HU-44 (call it after the hotel scope is active)."""
    return RevokeAllSessions(sessions, clock)


def get_current_user_reader() -> GetCurrentUser:
    return GetCurrentUser()


def get_refresh_cookie(settings: Annotated[Settings, Depends(get_settings)]) -> RefreshCookie:
    return hotel_refresh_cookie(settings.cookie_secure)


# --- Password recovery and activation (public routes: the hotel comes from the email or the link) ---


def get_public_auth_token_repository(session: DbSession) -> AuthTokenRepository:
    return SqlAlchemyAuthTokenRepository(session)


def get_public_email_queue(session: DbSession) -> EmailQueue:
    return SqlAlchemyEmailQueue(session)


def get_public_audit_log(session: DbSession) -> AuditLog:
    return SqlAlchemyAuditLog(session)


def get_request_password_reset(
    users: Annotated[UserRepository, Depends(get_user_repository)],
    tokens: Annotated[AuthTokenRepository, Depends(get_public_auth_token_repository)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
    email_queue: Annotated[EmailQueue, Depends(get_public_email_queue)],
    token_generator: Annotated[TokenGenerator, Depends(get_token_generator)],
    token_hasher: Annotated[TokenHasher, Depends(get_token_hasher)],
    limiter: Annotated[LoginAttemptLimiter, Depends(get_login_attempt_limiter)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> RequestPasswordReset:
    policy = PasswordResetPolicy(
        public_app_url=settings.require_public_app_url(),
        token_lifetime=settings.password_reset_token_lifetime,
    )
    return RequestPasswordReset(
        users,
        tokens,
        tenant_context,
        email_queue,
        token_generator,
        token_hasher,
        limiter,
        clock,
        policy,
    )


def get_auth_token_resolver(
    tokens: Annotated[AuthTokenRepository, Depends(get_public_auth_token_repository)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
    token_hasher: Annotated[TokenHasher, Depends(get_token_hasher)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> AuthTokenResolver:
    return AuthTokenResolver(tokens, users, hotels, tenant_context, token_hasher, clock)


def get_describe_auth_token(
    resolver: Annotated[AuthTokenResolver, Depends(get_auth_token_resolver)],
) -> DescribeAuthToken:
    return DescribeAuthToken(resolver)


def get_reset_password(
    resolver: Annotated[AuthTokenResolver, Depends(get_auth_token_resolver)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    tokens: Annotated[AuthTokenRepository, Depends(get_public_auth_token_repository)],
    revoke_all_sessions: Annotated[RevokeAllSessions, Depends(get_revoke_all_hotel_sessions)],
    email_queue: Annotated[EmailQueue, Depends(get_public_email_queue)],
    audit_log: Annotated[AuditLog, Depends(get_public_audit_log)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ResetPassword:
    return ResetPassword(
        resolver,
        users,
        tokens,
        revoke_all_sessions,
        email_queue,
        audit_log,
        password_hasher,
        clock,
    )


# --- Hotel scope (tenant context) ---


@dataclass(frozen=True, slots=True)
class HotelScope:
    """The hotel the current request (transaction) is scoped to."""

    hotel_id: int


def get_decode_access_token(
    lifecycle: Annotated[SessionLifecycle, Depends(get_hotel_session_lifecycle)],
) -> DecodeAccessToken:
    return DecodeAccessToken(lifecycle)


async def get_access_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    decode_access_token: Annotated[DecodeAccessToken, Depends(get_decode_access_token)],
) -> TokenClaims:
    """Claims of the hotel access token of the request (401 if it is missing or not valid)."""
    if credentials is None:
        raise InvalidSessionError
    return decode_access_token.execute(credentials.credentials)


async def get_hotel_scope(
    claims: Annotated[TokenClaims, Depends(get_access_claims)],
    tenant_context: Annotated[TenantContext, Depends(get_tenant_context)],
) -> HotelScope:
    """Single place that sets `app.hotel_id` for a request, before any hotel-scoped query.

    The hotel is the signed `hid` claim of the access token: it cannot be chosen by the client.
    Login and refresh (public routes) activate their hotel inside their use case, from the email
    and from the refresh token's `hid`.

    EXTENSION POINT (support sessions): a support token (`TokenType.SUPPORT_ACCESS`) carries its own
    `hid`; decode it here by token type and activate it the same way, so every route keeps working
    unchanged. Nothing else may call `TenantContext.activate` for a request.
    """
    if claims.hotel_id is None:  # pragma: no cover - hotel access tokens always carry `hid`
        raise InvalidSessionError
    await tenant_context.activate(claims.hotel_id)
    return HotelScope(claims.hotel_id)


# --- Authentication and authorization ---


async def get_authenticated_session(
    _scope: Annotated[HotelScope, Depends(get_hotel_scope)],
    claims: Annotated[TokenClaims, Depends(get_access_claims)],
    authenticate_session: Annotated[AuthenticateSession, Depends(get_authenticate_session)],
) -> AuthenticatedSession:
    return await authenticate_session.execute(claims)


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


# --- Hotel data of the authenticated user's hotel (built on the scoped session) ---


def get_scoped_user_repository(session: HotelScopedSession) -> UserRepository:
    return SqlAlchemyUserRepository(session)


def get_location_repository(session: HotelScopedSession) -> LocationRepository:
    return SqlAlchemyLocationRepository(session)


def get_auth_token_repository(session: HotelScopedSession) -> AuthTokenRepository:
    return SqlAlchemyAuthTokenRepository(session)


def get_email_queue(session: HotelScopedSession) -> EmailQueue:
    """Queue written in the request's transaction: if the request fails, the email is not queued."""
    return SqlAlchemyEmailQueue(session)


def get_account_setup_invitation(
    tokens: Annotated[AuthTokenRepository, Depends(get_auth_token_repository)],
    token_generator: Annotated[TokenGenerator, Depends(get_token_generator)],
    token_hasher: Annotated[TokenHasher, Depends(get_token_hasher)],
    email_queue: Annotated[EmailQueue, Depends(get_email_queue)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AccountSetupInvitation:
    policy = AccountSetupPolicy(
        public_app_url=settings.require_public_app_url(),
        token_lifetime=settings.account_setup_token_lifetime,
    )
    return AccountSetupInvitation(tokens, token_generator, token_hasher, email_queue, clock, policy)


def get_list_users(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
) -> ListUsers:
    return ListUsers(users)


def get_user_field_rules(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
) -> UserFieldRules:
    return UserFieldRules(users, locations)


def get_user_audit_trail(session: HotelScopedSession) -> UserAuditTrail:
    return SqlAlchemyUserAuditTrail(session)


def get_user_detail_loader(
    audit_trail: Annotated[UserAuditTrail, Depends(get_user_audit_trail)],
) -> UserDetailLoader:
    return UserDetailLoader(audit_trail)


def get_user_detail(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    detail_loader: Annotated[UserDetailLoader, Depends(get_user_detail_loader)],
) -> GetUser:
    return GetUser(users, detail_loader)


def get_create_user(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    rules: Annotated[UserFieldRules, Depends(get_user_field_rules)],
    invitation: Annotated[AccountSetupInvitation, Depends(get_account_setup_invitation)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateUser:
    return CreateUser(users, rules, invitation, audit_log)


def get_update_user(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    rules: Annotated[UserFieldRules, Depends(get_user_field_rules)],
    tokens: Annotated[AuthTokenRepository, Depends(get_auth_token_repository)],
    invitation: Annotated[AccountSetupInvitation, Depends(get_account_setup_invitation)],
    revoke_all_sessions: Annotated[RevokeAllSessions, Depends(get_revoke_all_hotel_sessions)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    detail_loader: Annotated[UserDetailLoader, Depends(get_user_detail_loader)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> UpdateUser:
    return UpdateUser(
        users, rules, tokens, invitation, revoke_all_sessions, audit_log, detail_loader, clock
    )


def get_deactivate_user(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    tokens: Annotated[AuthTokenRepository, Depends(get_auth_token_repository)],
    revoke_all_sessions: Annotated[RevokeAllSessions, Depends(get_revoke_all_hotel_sessions)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    detail_loader: Annotated[UserDetailLoader, Depends(get_user_detail_loader)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> DeactivateUser:
    return DeactivateUser(users, tokens, revoke_all_sessions, audit_log, detail_loader, clock)


def get_reactivate_user(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    detail_loader: Annotated[UserDetailLoader, Depends(get_user_detail_loader)],
) -> ReactivateUser:
    return ReactivateUser(users, audit_log, detail_loader)


def get_resend_invitation(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    invitation: Annotated[AccountSetupInvitation, Depends(get_account_setup_invitation)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> ResendInvitation:
    return ResendInvitation(users, invitation, audit_log)


def get_change_password(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    revoke_all_sessions: Annotated[RevokeAllSessions, Depends(get_revoke_all_hotel_sessions)],
    email_queue: Annotated[EmailQueue, Depends(get_email_queue)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    password_hasher: Annotated[PasswordHasher, Depends(get_password_hasher)],
    limiter: Annotated[LoginAttemptLimiter, Depends(get_login_attempt_limiter)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ChangePassword:
    return ChangePassword(
        users, revoke_all_sessions, email_queue, audit_log, password_hasher, limiter, clock
    )


def get_list_locations(
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
) -> ListLocations:
    return ListLocations(locations)


def get_create_location(
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateLocation:
    return CreateLocation(locations, audit_log)


def get_update_location(
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateLocation:
    return UpdateLocation(locations, audit_log)


def get_room_type_repository(session: HotelScopedSession) -> RoomTypeRepository:
    return SqlAlchemyRoomTypeRepository(session)


def get_list_room_types(
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
) -> ListRoomTypes:
    return ListRoomTypes(room_types)


def get_create_room_type(
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateRoomType:
    return CreateRoomType(room_types, audit_log)


def get_update_room_type(
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateRoomType:
    return UpdateRoomType(room_types, audit_log)


def get_room_repository(session: HotelScopedSession) -> RoomRepository:
    return SqlAlchemyRoomRepository(session)


def get_room_field_rules(
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
) -> RoomFieldRules:
    return RoomFieldRules(locations, room_types)


def get_list_rooms(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
) -> ListRooms:
    return ListRooms(rooms)


def get_create_room(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
    field_rules: Annotated[RoomFieldRules, Depends(get_room_field_rules)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateRoom:
    return CreateRoom(rooms, field_rules, audit_log)


def get_update_room(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
    field_rules: Annotated[RoomFieldRules, Depends(get_room_field_rules)],
    hotel_profiles: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    clock: Annotated[Clock, Depends(get_clock)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateRoom:
    return UpdateRoom(rooms, field_rules, hotel_profiles, clock, audit_log)


def get_season_repository(session: HotelScopedSession) -> SeasonRepository:
    return SqlAlchemySeasonRepository(session)


def get_season_field_rules(
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
) -> SeasonFieldRules:
    return SeasonFieldRules(room_types)


def get_list_seasons(
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
) -> ListSeasons:
    return ListSeasons(seasons)


def get_create_season(
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
    field_rules: Annotated[SeasonFieldRules, Depends(get_season_field_rules)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateSeason:
    return CreateSeason(seasons, field_rules, audit_log)


def get_update_season(
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
    field_rules: Annotated[SeasonFieldRules, Depends(get_season_field_rules)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateSeason:
    return UpdateSeason(seasons, field_rules, audit_log)


def get_quote_stay(
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
) -> QuoteStay:
    return QuoteStay(room_types, seasons)


def get_room_booking_repository(session: HotelScopedSession) -> RoomBookingRepository:
    return SqlAlchemyRoomBookingRepository(session)


def get_hotel_inventory_loader(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    bookings: Annotated[RoomBookingRepository, Depends(get_room_booking_repository)],
) -> HotelInventoryLoader:
    return HotelInventoryLoader(rooms, room_types, bookings)


def get_find_available_rooms(
    inventory: Annotated[HotelInventoryLoader, Depends(get_hotel_inventory_loader)],
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
) -> FindAvailableRooms:
    return FindAvailableRooms(inventory, seasons)


def get_get_availability_calendar(
    inventory: Annotated[HotelInventoryLoader, Depends(get_hotel_inventory_loader)],
) -> GetAvailabilityCalendar:
    return GetAvailabilityCalendar(inventory)


def get_guest_repository(session: HotelScopedSession) -> GuestRepository:
    return SqlAlchemyGuestRepository(session)


def get_search_guests(
    guests: Annotated[GuestRepository, Depends(get_guest_repository)],
) -> SearchGuests:
    return SearchGuests(guests)


def get_get_guest(guests: Annotated[GuestRepository, Depends(get_guest_repository)]) -> GetGuest:
    return GetGuest(guests)


def get_create_guest(
    guests: Annotated[GuestRepository, Depends(get_guest_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateGuest:
    return CreateGuest(guests, audit_log)


def get_update_guest(
    guests: Annotated[GuestRepository, Depends(get_guest_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateGuest:
    return UpdateGuest(guests, audit_log)


def get_hotel_policies_repository(session: HotelScopedSession) -> HotelPoliciesRepository:
    return SqlAlchemyHotelPoliciesRepository(session)


def get_get_policies(
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
) -> GetPolicies:
    return GetPolicies(policies)


def get_update_policies(
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdatePolicies:
    return UpdatePolicies(policies, audit_log)


def get_extra_charge_repository(session: HotelScopedSession) -> ExtraChargeRepository:
    return SqlAlchemyExtraChargeRepository(session)


def get_list_extra_charges(
    extra_charges: Annotated[ExtraChargeRepository, Depends(get_extra_charge_repository)],
) -> ListExtraCharges:
    return ListExtraCharges(extra_charges)


def get_create_extra_charge(
    extra_charges: Annotated[ExtraChargeRepository, Depends(get_extra_charge_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateExtraCharge:
    return CreateExtraCharge(extra_charges, audit_log)


def get_update_extra_charge(
    extra_charges: Annotated[ExtraChargeRepository, Depends(get_extra_charge_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> UpdateExtraCharge:
    return UpdateExtraCharge(extra_charges, audit_log)


# --- Reservations (HU-13) ---


def get_reservation_repository(session: HotelScopedSession) -> ReservationRepository:
    return SqlAlchemyReservationRepository(session)


def get_reservation_planner(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    seasons: Annotated[SeasonRepository, Depends(get_season_repository)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    bookings: Annotated[RoomBookingRepository, Depends(get_room_booking_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ReservationPlanner:
    return ReservationPlanner(rooms, room_types, seasons, policies, bookings, clock)


def get_quote_reservation(
    planner: Annotated[ReservationPlanner, Depends(get_reservation_planner)],
) -> QuoteReservation:
    return QuoteReservation(planner)


def get_create_reservation(
    planner: Annotated[ReservationPlanner, Depends(get_reservation_planner)],
    guests: Annotated[GuestRepository, Depends(get_guest_repository)],
    bookings: Annotated[RoomBookingRepository, Depends(get_room_booking_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    numbers: Annotated[DocumentNumberGenerator, Depends(get_document_number_generator)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> CreateReservation:
    return CreateReservation(planner, guests, bookings, reservations, numbers, audit_log)


# --- Emails to the guest (HU-29) ---


def get_reservation_email_context_reader(
    session: HotelScopedSession,
) -> ReservationEmailContextReader:
    return SqlAlchemyReservationEmailContextReader(session)


def get_guest_notifier(
    contexts: Annotated[
        ReservationEmailContextReader, Depends(get_reservation_email_context_reader)
    ],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    email_queue: Annotated[EmailQueue, Depends(get_email_queue)],
) -> GuestNotifier:
    return GuestNotifier(contexts, policies, email_queue)


def get_email_log_reader(session: HotelScopedSession) -> EmailLogReader:
    return SqlAlchemyEmailLogReader(session)


def get_list_reservation_emails(
    email_log: Annotated[EmailLogReader, Depends(get_email_log_reader)],
) -> ListReservationEmails:
    return ListReservationEmails(email_log)


# --- Cash shifts (HU-22) ---


def get_cash_shift_repository(session: HotelScopedSession) -> CashShiftRepository:
    return SqlAlchemyCashShiftRepository(session)


def get_open_cash_shift(
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> OpenCashShift:
    return OpenCashShift(shifts, locations, audit_log, clock)


def get_get_current_shift(
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
) -> GetCurrentShift:
    return GetCurrentShift(shifts)


def get_cash_shift_reader(session: HotelScopedSession) -> CashShiftReader:
    return SqlAlchemyCashShiftReader(session)


def get_cash_shift_detail_loader(
    reader: Annotated[CashShiftReader, Depends(get_cash_shift_reader)],
) -> CashShiftDetailLoader:
    return CashShiftDetailLoader(reader)


def get_close_cash_shift(
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
    reader: Annotated[CashShiftReader, Depends(get_cash_shift_reader)],
    loader: Annotated[CashShiftDetailLoader, Depends(get_cash_shift_detail_loader)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> CloseCashShift:
    return CloseCashShift(shifts, reader, loader, audit_log, clock)


def get_get_cash_shift(
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
    loader: Annotated[CashShiftDetailLoader, Depends(get_cash_shift_detail_loader)],
) -> GetCashShift:
    return GetCashShift(shifts, loader)


def get_list_cash_cuts(
    reader: Annotated[CashShiftReader, Depends(get_cash_shift_reader)],
) -> ListCashCuts:
    return ListCashCuts(reader)


def get_reservation_reader(session: HotelScopedSession) -> ReservationReader:
    return SqlAlchemyReservationReader(session)


# --- Daily panel (HU-45) ---


def get_daily_panel_reader(session: HotelScopedSession) -> DailyPanelReader:
    return SqlAlchemyDailyPanelReader(session)


def get_get_daily_panel(
    reader: Annotated[DailyPanelReader, Depends(get_daily_panel_reader)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
    shift_reader: Annotated[CashShiftReader, Depends(get_cash_shift_reader)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> GetDailyPanel:
    return GetDailyPanel(reader, policies, shifts, shift_reader, clock)


# --- Room status board (HU-24) ---


def get_room_board_reader(session: HotelScopedSession) -> RoomBoardReader:
    return SqlAlchemyRoomBoardReader(session)


def get_get_room_board(
    reader: Annotated[RoomBoardReader, Depends(get_room_board_reader)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> GetRoomBoard:
    return GetRoomBoard(reader, hotels, clock)


# --- Cleaning tasks (HU-25) ---


def get_cleaning_task_repository(session: HotelScopedSession) -> CleaningTaskRepository:
    return SqlAlchemyCleaningTaskRepository(session)


def get_cleaning_task_reader(session: HotelScopedSession) -> CleaningTaskReader:
    return SqlAlchemyCleaningTaskReader(session)


def get_staff_notification_repository(session: HotelScopedSession) -> StaffNotificationRepository:
    return SqlAlchemyStaffNotificationRepository(session)


def get_notification_inbox(session: HotelScopedSession) -> NotificationInbox:
    return SqlAlchemyNotificationInbox(session)


def get_list_my_notifications(
    inbox: Annotated[NotificationInbox, Depends(get_notification_inbox)],
) -> ListMyNotifications:
    return ListMyNotifications(inbox)


def get_mark_notification_read(
    inbox: Annotated[NotificationInbox, Depends(get_notification_inbox)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> MarkNotificationRead:
    return MarkNotificationRead(inbox, clock)


def get_mark_all_notifications_read(
    inbox: Annotated[NotificationInbox, Depends(get_notification_inbox)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> MarkAllNotificationsRead:
    return MarkAllNotificationsRead(inbox, clock)


@lru_cache
def get_push_sender() -> PushSender | None:
    """The Web Push channel (TEC-09); None without VAPID keys."""
    return build_push_sender(get_settings())


@lru_cache
def get_background_tasks() -> BackgroundTasks:
    """One per process: the application waits for its tasks when it stops."""
    return BackgroundTasks()


def get_push_notifier(
    session: HotelScopedSession,
    scope: Annotated[HotelScope, Depends(get_hotel_scope)],
    session_factory: Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)],
    sender: Annotated[PushSender | None, Depends(get_push_sender)],
    tasks: Annotated[BackgroundTasks, Depends(get_background_tasks)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> PushNotifier:
    """Sends after the commit of the request; without VAPID keys it only writes to the log."""
    if sender is None:
        return LoggingPushNotifier()
    deliver = DeliverPush(SqlAlchemyPushDeliveryScopeFactory(session_factory), sender, clock)
    return BackgroundPushNotifier(session, scope.hotel_id, deliver, tasks)


def get_push_subscription_repository(session: HotelScopedSession) -> PushSubscriptionRepository:
    return SqlAlchemyPushSubscriptionRepository(session)


def get_register_push_subscription(
    subscriptions: Annotated[PushSubscriptionRepository, Depends(get_push_subscription_repository)],
) -> RegisterPushSubscription:
    return RegisterPushSubscription(subscriptions)


def get_remove_push_subscription(
    subscriptions: Annotated[PushSubscriptionRepository, Depends(get_push_subscription_repository)],
) -> RemovePushSubscription:
    return RemovePushSubscription(subscriptions)


def get_list_cleaning_tasks(
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    hotels: Annotated[HotelProfileReader, Depends(get_hotel_profile_reader)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ListCleaningTasks:
    return ListCleaningTasks(reader, hotels, clock)


def get_list_cleaning_staff(
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    locations: Annotated[LocationRepository, Depends(get_location_repository)],
) -> ListCleaningStaff:
    return ListCleaningStaff(reader, locations)


def get_assign_cleaning_task(
    tasks: Annotated[CleaningTaskRepository, Depends(get_cleaning_task_repository)],
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    notifications: Annotated[
        StaffNotificationRepository, Depends(get_staff_notification_repository)
    ],
    push: Annotated[PushNotifier, Depends(get_push_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> AssignCleaningTask:
    return AssignCleaningTask(tasks, reader, users, notifications, push, audit_log, clock)


def get_dirty_room_notifier(
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    notifications: Annotated[
        StaffNotificationRepository, Depends(get_staff_notification_repository)
    ],
    push: Annotated[PushNotifier, Depends(get_push_notifier)],
) -> DirtyRoomNotifier:
    return DirtyRoomNotifier(reader, notifications, push)


def get_take_cleaning_task(
    tasks: Annotated[CleaningTaskRepository, Depends(get_cleaning_task_repository)],
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> TakeCleaningTask:
    return TakeCleaningTask(tasks, reader, audit_log, clock)


def get_cleaning_progress_repository(session: HotelScopedSession) -> CleaningProgressRepository:
    return SqlAlchemyCleaningProgressRepository(session)


def get_maintenance_report_reader(session: HotelScopedSession) -> MaintenanceReportReader:
    return SqlAlchemyMaintenanceReportReader(session)


@lru_cache
def get_file_storage() -> FileStorage:
    """The private file store chosen by `STAYSYNC_STORAGE_BACKEND`, built once per process."""
    return build_file_storage(get_settings())


def get_photo_processor() -> PhotoProcessor:
    return PillowPhotoProcessor()


def get_maintenance_photo(
    reports: Annotated[MaintenanceReportReader, Depends(get_maintenance_report_reader)],
    storage: Annotated[FileStorage, Depends(get_file_storage)],
) -> GetMaintenancePhoto:
    return GetMaintenancePhoto(reports, storage)


def get_store_maintenance_photo(
    processor: Annotated[PhotoProcessor, Depends(get_photo_processor)],
    storage: Annotated[FileStorage, Depends(get_file_storage)],
) -> StoreMaintenancePhoto:
    return StoreMaintenancePhoto(processor, storage)


async def get_staged_maintenance_photos(
    store: Annotated[StoreMaintenancePhoto, Depends(get_store_maintenance_photo)],
) -> AsyncIterator[StagedMaintenancePhotos]:
    """The photos of the request that no commit has confirmed yet are deleted when the request ends.

    The default ("request") scope is on purpose: it ends AFTER the transaction (`DbSession`, "function"
    scope), so a commit that fails is covered too.
    """
    staged = StagedMaintenancePhotos(store)
    try:
        yield staged
    finally:
        await staged.discard_unconfirmed()


def get_maintenance_report_catalog(session: HotelScopedSession) -> MaintenanceReportCatalog:
    return SqlAlchemyMaintenanceReportCatalog(session)


def get_maintenance_report_repository(session: HotelScopedSession) -> MaintenanceReportRepository:
    return SqlAlchemyMaintenanceReportRepository(session)


def get_manager_notifier(
    users: Annotated[UserRepository, Depends(get_scoped_user_repository)],
    notifications: Annotated[
        StaffNotificationRepository, Depends(get_staff_notification_repository)
    ],
    push: Annotated[PushNotifier, Depends(get_push_notifier)],
) -> ManagerNotifier:
    return ManagerNotifier(users, notifications, push)


def get_report_failure(
    session: HotelScopedSession,
    reports: Annotated[MaintenanceReportRepository, Depends(get_maintenance_report_repository)],
    catalog: Annotated[MaintenanceReportCatalog, Depends(get_maintenance_report_catalog)],
    photos: Annotated[StagedMaintenancePhotos, Depends(get_staged_maintenance_photos)],
    managers: Annotated[ManagerNotifier, Depends(get_manager_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ReportFailure:
    # The session only lives for this request, so the listener goes away with it.
    event.listen(session.sync_session, "after_commit", lambda _session: photos.confirm())
    return ReportFailure(reports, catalog, photos, managers, audit_log, clock)


def get_list_maintenance_reports(
    catalog: Annotated[MaintenanceReportCatalog, Depends(get_maintenance_report_catalog)],
) -> ListMaintenanceReports:
    return ListMaintenanceReports(catalog)


def get_get_maintenance_report(
    catalog: Annotated[MaintenanceReportCatalog, Depends(get_maintenance_report_catalog)],
) -> GetMaintenanceReport:
    return GetMaintenanceReport(catalog)


def get_start_repair(
    reports: Annotated[MaintenanceReportRepository, Depends(get_maintenance_report_repository)],
    catalog: Annotated[MaintenanceReportCatalog, Depends(get_maintenance_report_catalog)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> StartRepair:
    return StartRepair(reports, catalog, audit_log)


def get_close_report(
    reports: Annotated[MaintenanceReportRepository, Depends(get_maintenance_report_repository)],
    reader: Annotated[MaintenanceReportReader, Depends(get_maintenance_report_reader)],
    catalog: Annotated[MaintenanceReportCatalog, Depends(get_maintenance_report_catalog)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> CloseReport:
    return CloseReport(reports, reader, catalog, audit_log, clock)


def get_start_cleaning_task(
    progress: Annotated[CleaningProgressRepository, Depends(get_cleaning_progress_repository)],
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    reports: Annotated[MaintenanceReportReader, Depends(get_maintenance_report_reader)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> StartCleaningTask:
    return StartCleaningTask(progress, reader, reports, audit_log, clock)


def get_finish_cleaning_task(
    progress: Annotated[CleaningProgressRepository, Depends(get_cleaning_progress_repository)],
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
    reports: Annotated[MaintenanceReportReader, Depends(get_maintenance_report_reader)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> FinishCleaningTask:
    return FinishCleaningTask(progress, reader, reports, audit_log, clock)


def get_my_cleaning_task(
    reader: Annotated[CleaningTaskReader, Depends(get_cleaning_task_reader)],
) -> GetMyCleaningTask:
    return GetMyCleaningTask(reader)


def get_list_pending_cleaning_tasks(
    list_tasks: Annotated[ListCleaningTasks, Depends(get_list_cleaning_tasks)],
) -> ListPendingCleaningTasks:
    return ListPendingCleaningTasks(list_tasks)


def get_list_my_cleaning_tasks(
    list_tasks: Annotated[ListCleaningTasks, Depends(get_list_cleaning_tasks)],
) -> ListMyCleaningTasks:
    return ListMyCleaningTasks(list_tasks)


# --- Check-in (HU-18) ---


def get_check_in_repository(session: HotelScopedSession) -> CheckInRepository:
    return SqlAlchemyCheckInRepository(session)


def get_realtime_event_publisher(session: HotelScopedSession) -> RealtimeEventPublisher:
    """`pg_notify` in the request's transaction: delivered on commit, dropped on rollback."""
    return PostgresRealtimeEventPublisher(session)


@lru_cache
def get_event_hub() -> EventHub:
    """The subscribers of this process; the lifespan connects the listener that feeds it."""
    return EventHub()


def get_check_in_planner(
    rooms: Annotated[RoomRepository, Depends(get_room_repository)],
    room_types: Annotated[RoomTypeRepository, Depends(get_room_type_repository)],
    check_ins: Annotated[CheckInRepository, Depends(get_check_in_repository)],
) -> CheckInPlanner:
    return CheckInPlanner(rooms, room_types, check_ins)


def get_quote_check_in(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    planner: Annotated[CheckInPlanner, Depends(get_check_in_planner)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> QuoteCheckIn:
    return QuoteCheckIn(reader, planner, policies, clock)


def get_check_in_reservation(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    planner: Annotated[CheckInPlanner, Depends(get_check_in_planner)],
    check_ins: Annotated[CheckInRepository, Depends(get_check_in_repository)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> CheckInReservation:
    return CheckInReservation(payments, reader, planner, check_ins, policies, audit_log, clock)


# --- Extra charges of the stay (HU-19) ---


def get_reservation_charge_repository(session: HotelScopedSession) -> ReservationChargeRepository:
    return SqlAlchemyReservationChargeRepository(session)


def get_add_reservation_charge(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    catalog: Annotated[ExtraChargeRepository, Depends(get_extra_charge_repository)],
    charges: Annotated[ReservationChargeRepository, Depends(get_reservation_charge_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> AddReservationCharge:
    return AddReservationCharge(payments, reader, catalog, charges, audit_log, clock)


def get_list_reservation_charges(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    charges: Annotated[ReservationChargeRepository, Depends(get_reservation_charge_repository)],
) -> ListReservationCharges:
    return ListReservationCharges(reader, charges)


# --- Check-out and account statement (HU-20) ---


def get_check_out_repository(session: HotelScopedSession) -> CheckOutRepository:
    return SqlAlchemyCheckOutRepository(session)


def get_get_account_statement(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    charges: Annotated[ReservationChargeRepository, Depends(get_reservation_charge_repository)],
    catalog: Annotated[ExtraChargeRepository, Depends(get_extra_charge_repository)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> GetAccountStatement:
    return GetAccountStatement(reader, charges, catalog, policies, clock)


def get_check_out_reservation(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    check_outs: Annotated[CheckOutRepository, Depends(get_check_out_repository)],
    dirty_room_notifier: Annotated[DirtyRoomNotifier, Depends(get_dirty_room_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> CheckOutReservation:
    return CheckOutReservation(payments, check_outs, dirty_room_notifier, audit_log, clock)


# --- Payments and receipts (HU-21) ---


def get_payment_repository(session: HotelScopedSession) -> PaymentRepository:
    return SqlAlchemyPaymentRepository(session)


def get_scoped_hotel_profile_reader(session: HotelScopedSession) -> HotelProfileReader:
    return SqlAlchemyHotelProfileReader(session)


def get_register_payment(
    shifts: Annotated[CashShiftRepository, Depends(get_cash_shift_repository)],
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    numbers: Annotated[DocumentNumberGenerator, Depends(get_document_number_generator)],
    notifier: Annotated[GuestNotifier, Depends(get_guest_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
    check_in_quote: Annotated[QuoteCheckIn, Depends(get_quote_check_in)],
) -> RegisterPayment:
    return RegisterPayment(
        shifts, payments, reservations, numbers, notifier, audit_log, clock, check_in_quote
    )


def get_get_receipt(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
) -> GetReceipt:
    return GetReceipt(payments)


def get_mark_receipt_printed(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> MarkReceiptPrinted:
    return MarkReceiptPrinted(payments, audit_log, clock)


def get_send_receipt_by_email(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    hotel_profile: Annotated[HotelProfileReader, Depends(get_scoped_hotel_profile_reader)],
    email_queue: Annotated[EmailQueue, Depends(get_email_queue)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> SendReceiptByEmail:
    return SendReceiptByEmail(payments, hotel_profile, email_queue, audit_log)


# --- Reservation status, list and detail (HU-14) ---


def get_list_reservations(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
) -> ListReservations:
    return ListReservations(reader)


def get_get_reservation(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> GetReservation:
    return GetReservation(reader, policies, clock)


def get_list_reservation_status_history(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
) -> ListReservationStatusHistory:
    return ListReservationStatusHistory(reader)


def get_rollback_reservation_status(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> RollbackReservationStatus:
    return RollbackReservationStatus(payments, reservations, policies, audit_log, clock)


# --- Cancel and No-show (HU-16) ---


def get_cancel_reservation(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    notifier: Annotated[GuestNotifier, Depends(get_guest_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> CancelReservation:
    return CancelReservation(payments, reservations, notifier, audit_log, clock)


def get_mark_reservation_no_show(
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> MarkReservationNoShow:
    return MarkReservationNoShow(payments, reservations, policies, audit_log, clock)


# --- Modify a reservation (HU-15) ---


def get_stay_changer(
    planner: Annotated[ReservationPlanner, Depends(get_reservation_planner)],
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    bookings: Annotated[RoomBookingRepository, Depends(get_room_booking_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> StayChanger:
    return StayChanger(planner, payments, reader, bookings, reservations, clock)


def get_quote_stay_change(
    changer: Annotated[StayChanger, Depends(get_stay_changer)],
) -> QuoteStayChange:
    return QuoteStayChange(changer)


def get_modify_reservation(
    changer: Annotated[StayChanger, Depends(get_stay_changer)],
    notifier: Annotated[GuestNotifier, Depends(get_guest_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> ModifyReservation:
    return ModifyReservation(changer, notifier, audit_log)


# --- Reschedule a reservation (HU-17) ---


def get_rescheduling_windows(
    policies: Annotated[HotelPoliciesRepository, Depends(get_hotel_policies_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ReschedulingWindows:
    return ReschedulingWindows(policies, clock)


def get_rescheduling_changer(
    planner: Annotated[ReservationPlanner, Depends(get_reservation_planner)],
    payments: Annotated[PaymentRepository, Depends(get_payment_repository)],
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    bookings: Annotated[RoomBookingRepository, Depends(get_room_booking_repository)],
    reservations: Annotated[ReservationRepository, Depends(get_reservation_repository)],
    clock: Annotated[Clock, Depends(get_clock)],
    windows: Annotated[ReschedulingWindows, Depends(get_rescheduling_windows)],
) -> StayChanger:
    return StayChanger(
        planner, payments, reader, bookings, reservations, clock, ReschedulingRule(windows)
    )


def get_get_rescheduling_window(
    reader: Annotated[ReservationReader, Depends(get_reservation_reader)],
    windows: Annotated[ReschedulingWindows, Depends(get_rescheduling_windows)],
) -> GetReschedulingWindow:
    return GetReschedulingWindow(reader, windows)


def get_quote_reschedule(
    changer: Annotated[StayChanger, Depends(get_rescheduling_changer)],
) -> QuoteReschedule:
    return QuoteReschedule(changer)


def get_reschedule_reservation(
    changer: Annotated[StayChanger, Depends(get_rescheduling_changer)],
    notifier: Annotated[GuestNotifier, Depends(get_guest_notifier)],
    audit_log: Annotated[AuditLog, Depends(get_audit_log)],
) -> RescheduleReservation:
    return RescheduleReservation(changer, notifier, audit_log)
