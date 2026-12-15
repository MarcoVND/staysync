from dataclasses import replace
from datetime import timedelta

import pytest

from backend.application.auth import GetCurrentUser, LoginCommand
from backend.domain.access import Module
from backend.domain.errors import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidSessionError,
    WeakPasswordError,
)
from backend.domain.users import NewUser, UserRole
from tests.unit.conftest import MAX_LIFETIME, PASSWORD
from tests.unit.fakes import DEFAULT_HOTEL_ID

pytestmark = pytest.mark.usefixtures("manager")


# --- LoginUser ---


async def test_login_with_valid_credentials_returns_token_and_role_data(
    login_user, sessions, manager
):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert result.token
    assert result.current_user.user.id == manager.id
    assert result.current_user.home_module == Module.DASHBOARD
    assert Module.REPORTS in result.current_user.modules
    assert len(sessions.sessions) == 1


async def test_login_stores_only_the_token_hash(login_user, sessions):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    stored = next(iter(sessions.sessions.values()))
    assert stored.token_hash != result.token


async def test_login_sets_absolute_expiry_from_start(login_user, sessions, clock):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    stored = next(iter(sessions.sessions.values()))
    assert stored.expires_at == clock.now() + MAX_LIFETIME


async def test_login_ignores_email_case_and_surrounding_spaces(login_user):
    result = await login_user.execute(LoginCommand("  Ana@Hotel.MX ", PASSWORD))

    assert result.current_user.user.email == "ana@hotel.mx"


async def test_login_records_last_login(login_user, users, manager, clock):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert users.users[manager.id].last_login_at == clock.now()


async def test_two_logins_create_independent_sessions(login_user, sessions):
    first = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))
    second = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert first.token != second.token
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


# --- AuthenticateSession ---


async def login(login_user) -> str:
    return (await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))).token


async def test_authenticate_valid_token_returns_user(login_user, authenticate_session, manager):
    token = await login(login_user)

    authenticated = await authenticate_session.execute(token)

    assert authenticated.user.id == manager.id


async def test_authenticate_unknown_token_fails(authenticate_session):
    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute("never-issued")


async def test_authenticate_fails_after_idle_timeout(login_user, authenticate_session, clock):
    token = await login(login_user)
    clock.advance(timedelta(minutes=31))

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(token)


async def test_activity_extends_the_session(login_user, authenticate_session, clock):
    token = await login(login_user)
    clock.advance(timedelta(minutes=20))
    await authenticate_session.execute(token)
    clock.advance(timedelta(minutes=20))

    await authenticate_session.execute(token)


async def test_authenticate_fails_after_absolute_lifetime_despite_activity(
    login_user, authenticate_session, clock
):
    token = await login(login_user)
    for _ in range(24):  # 24 x 29 min = 11 h 36 min
        clock.advance(timedelta(minutes=29))
        await authenticate_session.execute(token)
    clock.advance(timedelta(minutes=29))  # 12 h 5 min after login

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(token)


async def test_authenticate_fails_when_user_was_deactivated(
    login_user, authenticate_session, users, manager
):
    token = await login(login_user)
    users.deactivate(manager.id)

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(token)


async def test_rejected_authentication_does_not_extend_the_session(
    login_user, authenticate_session, sessions, clock
):
    token = await login(login_user)
    last_activity = next(iter(sessions.sessions.values())).last_activity_at
    clock.advance(timedelta(minutes=31))

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(token)

    assert next(iter(sessions.sessions.values())).last_activity_at == last_activity


# --- LogoutUser ---


async def test_logout_revokes_the_session(login_user, authenticate_session, logout_user):
    token = await login(login_user)
    authenticated = await authenticate_session.execute(token)

    await logout_user.execute(authenticated.session)

    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(token)


async def test_logout_keeps_other_sessions_active(login_user, authenticate_session, logout_user):
    computer_token = await login(login_user)
    phone_token = await login(login_user)
    phone_session = (await authenticate_session.execute(phone_token)).session

    await logout_user.execute(phone_session)

    await authenticate_session.execute(computer_token)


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
        (UserRole.HOUSEKEEPING, Module.HOUSEKEEPING, set(Module) - {Module.HOUSEKEEPING}),
    ],
)
def test_get_current_user_returns_home_module_and_allowed_modules(
    manager, role, home_module, forbidden
):
    data = GetCurrentUser().execute(replace(manager, role=role))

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


async def test_create_initial_manager_accepts_exactly_eight_characters(create_initial_manager):
    await create_initial_manager.execute("Luis", "luis@hotel.mx", "12345678")


# --- Tenant context ---


async def test_login_activates_the_hotel_of_the_user_before_reading_it(login_user, tenant_context):
    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert tenant_context.activated_hotel_ids == [DEFAULT_HOTEL_ID]


async def test_login_with_unknown_email_activates_no_hotel(login_user, tenant_context):
    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand("nadie@hotel.mx", PASSWORD))

    assert tenant_context.activated_hotel_ids == []


async def test_resolve_session_hotel_returns_the_hotel_of_the_token(
    login_user, resolve_session_hotel
):
    result = await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))

    assert await resolve_session_hotel.execute(result.token) == DEFAULT_HOTEL_ID


async def test_resolve_session_hotel_rejects_unknown_token(resolve_session_hotel):
    with pytest.raises(InvalidSessionError):
        await resolve_session_hotel.execute("unknown")
