from dataclasses import replace
from datetime import timedelta

import pytest

from backend.application.auth import GetCurrentUser, LoginCommand
from backend.domain.access import Module
from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    EmailAlreadyRegisteredError,
    HotelUnavailableError,
    InvalidCredentialsError,
    InvalidSessionError,
    WeakPasswordError,
)
from backend.domain.users import NewUser, UserRole
from tests.unit.conftest import HOTEL_POLICY, PASSWORD
from tests.unit.fakes import DEFAULT_HOTEL_ID

pytestmark = pytest.mark.usefixtures("manager")


# --- LoginUser ---


async def test_login_with_valid_credentials_returns_tokens_and_role_data(
    login_user, sessions, manager
):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert result.tokens.access_token
    assert result.tokens.refresh_token
    assert result.tokens.access_expires_in_seconds == 15 * 60
    assert result.current_user.user.id == manager.id
    assert result.current_user.hotel.name == "Hotel Real del Gorrión"
    assert result.current_user.home_module == Module.DASHBOARD
    assert Module.REPORTS in result.current_user.modules
    assert len(sessions.sessions) == 1


async def test_login_stores_only_the_hash_of_the_current_refresh_token(
    login_user, sessions, token_hasher
):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    stored = next(iter(sessions.sessions.values()))
    assert stored.refresh_token_hash == token_hasher.hash(result.tokens.refresh_token)
    assert stored.refresh_token_hash != result.tokens.refresh_token


async def test_login_sets_absolute_expiry_from_start(login_user, sessions, clock):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    stored = next(iter(sessions.sessions.values()))
    assert stored.expires_at == clock.now() + HOTEL_POLICY.max_lifetime


async def test_login_ignores_email_case_and_surrounding_spaces(login_user):
    result = await login_user.execute(LoginCommand("  Ana@Hotel.MX ", PASSWORD))

    assert result.current_user.user.email == "ana@hotel.mx"


async def test_login_records_last_login(login_user, users, manager, clock):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert users.users[manager.id].last_login_at == clock.now()


async def test_two_logins_create_independent_sessions(login_user, sessions):
    first = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))
    second = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert first.tokens.refresh_token != second.tokens.refresh_token
    assert len(sessions.sessions) == 2


async def test_login_with_wrong_password_fails_without_session(login_user, sessions):
    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("ana@hotel.mx", "incorrecta"))
    assert not sessions.sessions


async def test_login_with_unknown_email_fails_and_still_verifies_a_hash(
    login_user, sessions, hasher
):
    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("nadie@hotel.mx", PASSWORD))

    assert not sessions.sessions
    assert hasher.verify_calls == [hasher.hash("dummy")]


async def test_login_with_inactive_user_fails(login_user, users, manager, sessions):
    users.deactivate(manager.id)

    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))
    assert not sessions.sessions


async def test_login_with_user_without_password_fails(login_user, users, sessions):
    await users.add(NewUser("Luis", "luis@hotel.mx", None, UserRole.RECEPTIONIST))

    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("luis@hotel.mx", PASSWORD))
    assert not sessions.sessions


@pytest.mark.parametrize("status", [HotelStatus.SUSPENDED, HotelStatus.CANCELLED])
async def test_login_to_an_unavailable_hotel_is_forbidden_with_the_right_password(
    login_user, users, sessions, status
):
    users.hotel_status = status

    with pytest.raises(HotelUnavailableError):
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))
    assert not sessions.sessions


async def test_an_unavailable_hotel_is_not_revealed_to_a_wrong_password(login_user, users):
    users.hotel_status = HotelStatus.SUSPENDED

    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("ana@hotel.mx", "incorrecta"))


async def test_a_trial_hotel_can_log_in(login_user, users):
    users.hotel_status = HotelStatus.TRIAL

    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))


# --- AuthenticateSession ---


async def login(login_user) -> str:
    return (await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))).tokens.access_token


async def authenticate(decode_access_token, authenticate_session, token: str):
    return await authenticate_session.execute(decode_access_token.execute(token))


async def test_authenticate_valid_token_returns_user_and_hotel(
    login_user, decode_access_token, authenticate_session, manager
):
    token = await login(login_user)

    authenticated = await authenticate(decode_access_token, authenticate_session, token)

    assert authenticated.user.id == manager.id
    assert authenticated.hotel.timezone == "America/Mexico_City"


async def test_unknown_token_fails(decode_access_token):
    with pytest.raises(InvalidSessionError):
        decode_access_token.execute("never-issued")


async def test_access_token_expires_after_15_minutes(login_user, decode_access_token, clock):
    token = await login(login_user)
    clock.advance(timedelta(minutes=14))
    decode_access_token.execute(token)
    clock.advance(timedelta(minutes=1))

    with pytest.raises(InvalidSessionError):
        decode_access_token.execute(token)


async def test_authenticate_fails_after_the_8_hour_idle_timeout(
    login_user, decode_access_token, authenticate_session, sessions, clock
):
    token = await login(login_user)
    claims = decode_access_token.execute(token)
    clock.advance(timedelta(hours=8))

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(claims)


async def test_activity_extends_the_session(
    login_user, decode_access_token, authenticate_session, sessions, clock
):
    token = await login(login_user)
    claims = decode_access_token.execute(token)
    clock.advance(timedelta(hours=7))
    await authenticate_session.execute(claims)
    clock.advance(timedelta(hours=4))

    await authenticate_session.execute(claims)

    assert next(iter(sessions.sessions.values())).last_activity_at == clock.now()


async def test_authenticate_fails_after_absolute_lifetime_despite_activity(
    login_user, decode_access_token, authenticate_session, clock
):
    claims = decode_access_token.execute(await login(login_user))
    for _ in range(24):  # 24 x 29 min = 11 h 36 min, always active
        clock.advance(timedelta(minutes=29))
        await authenticate_session.execute(claims)
    clock.advance(timedelta(minutes=29))  # 12 h 5 min after login

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(claims)


async def test_authenticate_fails_when_user_was_deactivated(
    login_user, decode_access_token, authenticate_session, users, manager
):
    token = await login(login_user)
    users.deactivate(manager.id)

    with pytest.raises(InvalidSessionError):
        await authenticate(decode_access_token, authenticate_session, token)


@pytest.mark.parametrize("status", [HotelStatus.SUSPENDED, HotelStatus.CANCELLED])
async def test_authenticate_fails_at_once_when_the_hotel_is_suspended(
    login_user, decode_access_token, authenticate_session, hotels, status
):
    token = await login(login_user)
    hotels.status = status

    with pytest.raises(HotelUnavailableError):
        await authenticate(decode_access_token, authenticate_session, token)


async def test_rejected_authentication_does_not_extend_the_session(
    login_user, decode_access_token, authenticate_session, sessions, hotels
):
    token = await login(login_user)
    last_activity = next(iter(sessions.sessions.values())).last_activity_at
    hotels.status = HotelStatus.SUSPENDED

    with pytest.raises(HotelUnavailableError):
        await authenticate(decode_access_token, authenticate_session, token)

    assert next(iter(sessions.sessions.values())).last_activity_at == last_activity


async def test_a_token_of_another_session_owner_is_rejected(
    login_user, decode_access_token, authenticate_session, sessions
):
    token = await login(login_user)
    session = next(iter(sessions.sessions.values()))
    sessions.sessions[session.id] = replace(session, owner_id=999)

    with pytest.raises(InvalidSessionError):
        await authenticate(decode_access_token, authenticate_session, token)


# --- LogoutUser ---


async def test_logout_revokes_the_session(
    login_user, decode_access_token, authenticate_session, logout_user
):
    token = await login(login_user)
    authenticated = await authenticate(decode_access_token, authenticate_session, token)

    await logout_user.execute(authenticated.session)

    with pytest.raises(InvalidSessionError):
        await authenticate(decode_access_token, authenticate_session, token)


async def test_logout_keeps_other_sessions_active(
    login_user, decode_access_token, authenticate_session, logout_user
):
    computer_token = await login(login_user)
    phone_token = await login(login_user)
    phone_session = (
        await authenticate(decode_access_token, authenticate_session, phone_token)
    ).session

    await logout_user.execute(phone_session)

    await authenticate(decode_access_token, authenticate_session, computer_token)


# --- GetCurrentUser ---


@pytest.mark.parametrize(
    ("role", "home_module", "forbidden"),
    [
        (UserRole.MANAGER, Module.DASHBOARD, set()),
        (
            UserRole.RECEPTIONIST,
            Module.RESERVATIONS,
            {Module.REPORTS, Module.CONFIGURATION, Module.USERS},
        ),
        (
            UserRole.HOUSEKEEPING,
            Module.HOUSEKEEPING,
            set(Module) - {Module.HOUSEKEEPING, Module.LOCATIONS, Module.ROOMS},
        ),
    ],
)
async def test_get_current_user_returns_home_module_and_allowed_modules(
    manager, hotels, role, home_module, forbidden
):
    hotel = await hotels.get_current()
    data = GetCurrentUser().execute(replace(manager, role=role), hotel)

    assert data.home_module == home_module
    assert forbidden.isdisjoint(data.modules)


# --- CreateInitialManager ---


async def test_create_initial_manager_creates_active_manager_who_can_log_in(
    create_initial_manager, login_user
):
    user = await create_initial_manager.execute("  Luis Pérez ", "Luis@Hotel.mx", "Segura1234")

    assert user.role == UserRole.MANAGER
    assert user.is_active
    assert user.email == "luis@hotel.mx"
    assert user.full_name == "Luis Pérez"
    result = await login_user.execute(LoginCommand("luis@hotel.mx", "Segura1234"))
    assert result.current_user.user.id == user.id


async def test_create_initial_manager_rejects_duplicate_email(create_initial_manager, users):
    with pytest.raises(EmailAlreadyRegisteredError):
        await create_initial_manager.execute("Otra Ana", "ANA@hotel.mx", "Segura1234")
    assert len(users.users) == 1


async def test_create_initial_manager_rejects_short_password(create_initial_manager, users):
    with pytest.raises(WeakPasswordError):
        await create_initial_manager.execute("Luis", "luis@hotel.mx", "corta12")
    assert len(users.users) == 1


async def test_create_initial_manager_accepts_exactly_ten_characters(create_initial_manager):
    await create_initial_manager.execute("Luis", "luis@hotel.mx", "1234567890")


# --- Tenant context ---


async def test_login_activates_the_hotel_of_the_user_before_reading_it(login_user, tenant_context):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert tenant_context.activated_hotel_ids == [DEFAULT_HOTEL_ID]


async def test_login_with_unknown_email_activates_no_hotel(login_user, tenant_context):
    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("nadie@hotel.mx", PASSWORD))

    assert tenant_context.activated_hotel_ids == []


async def test_decode_access_token_returns_the_hotel_of_the_signed_claim(
    login_user, decode_access_token
):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert decode_access_token.execute(result.tokens.access_token).hotel_id == DEFAULT_HOTEL_ID
