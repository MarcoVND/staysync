from datetime import timedelta

import pytest

from backend.application.auth import LoginCommand
from backend.application.sessions import RevokeAllSessions
from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    HotelUnavailableError,
    InvalidSessionError,
    RefreshTokenReusedError,
)
from backend.domain.sessions import NewSession
from backend.domain.tokens import TokenType
from tests.unit.conftest import HOTEL_POLICY, PASSWORD, PLATFORM_POLICY
from tests.unit.fakes import DEFAULT_HOTEL_ID

pytestmark = pytest.mark.usefixtures("manager")


async def logged_in(login_user):
    return await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD))


# --- Rotation ---


async def test_refresh_returns_new_tokens_and_rotates_the_stored_hash(
    login_user, refresh_session, sessions, token_hasher
):
    first = (await logged_in(login_user)).tokens

    second = (await refresh_session.execute(first.refresh_token)).tokens

    assert second.refresh_token != first.refresh_token
    assert second.access_token != first.access_token
    stored = next(iter(sessions.sessions.values()))
    assert stored.refresh_token_hash == token_hasher.hash(second.refresh_token)
    assert len(sessions.sessions) == 1


async def test_refresh_activates_the_hotel_of_the_signed_claim(
    login_user, refresh_session, tenant_context
):
    tokens = (await logged_in(login_user)).tokens
    tenant_context.activated_hotel_ids.clear()

    await refresh_session.execute(tokens.refresh_token)

    assert tenant_context.activated_hotel_ids == [DEFAULT_HOTEL_ID]


async def test_refresh_returns_the_user_and_hotel(login_user, refresh_session, manager):
    tokens = (await logged_in(login_user)).tokens

    result = await refresh_session.execute(tokens.refresh_token)

    assert result.current_user.user.id == manager.id
    assert result.current_user.hotel.name == "Hotel Real del Gorrión"


async def test_refresh_updates_the_last_activity(login_user, refresh_session, sessions, clock):
    tokens = (await logged_in(login_user)).tokens
    clock.advance(timedelta(hours=3))

    await refresh_session.execute(tokens.refresh_token)

    assert next(iter(sessions.sessions.values())).last_activity_at == clock.now()


async def test_the_rotated_chain_keeps_working(login_user, refresh_session):
    refresh_token = (await logged_in(login_user)).tokens.refresh_token

    for _ in range(3):
        refresh_token = (await refresh_session.execute(refresh_token)).tokens.refresh_token


async def test_a_rotated_access_token_authenticates(
    login_user, refresh_session, decode_access_token, authenticate_session, manager
):
    tokens = (await logged_in(login_user)).tokens
    rotated = (await refresh_session.execute(tokens.refresh_token)).tokens

    authenticated = await authenticate_session.execute(
        decode_access_token.execute(rotated.access_token)
    )

    assert authenticated.user.id == manager.id


# --- Reuse detection ---


async def test_reusing_an_old_refresh_token_revokes_the_whole_session(
    login_user, refresh_session, decode_access_token, authenticate_session, sessions
):
    old = (await logged_in(login_user)).tokens
    new = (await refresh_session.execute(old.refresh_token)).tokens

    with pytest.raises(RefreshTokenReusedError):
        await refresh_session.execute(old.refresh_token)

    assert next(iter(sessions.sessions.values())).revoked_at is not None
    # Neither the thief nor the owner can continue: the newest tokens are dead too.
    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(new.refresh_token)
    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(decode_access_token.execute(new.access_token))


async def test_reuse_only_revokes_that_session(login_user, refresh_session, sessions):
    computer = (await logged_in(login_user)).tokens
    phone = (await logged_in(login_user)).tokens
    await refresh_session.execute(computer.refresh_token)

    with pytest.raises(RefreshTokenReusedError):
        await refresh_session.execute(computer.refresh_token)

    await refresh_session.execute(phone.refresh_token)
    assert sorted(s.revoked_at is not None for s in sessions.sessions.values()) == [False, True]


async def test_a_concurrent_rotation_is_treated_as_a_reuse(login_user, lifecycle, sessions):
    tokens = (await logged_in(login_user)).tokens
    claims = lifecycle.decode_refresh_token(tokens.refresh_token)
    session = await lifecycle.load_for_refresh(claims, tokens.refresh_token)
    await lifecycle.rotate(session, "manager", DEFAULT_HOTEL_ID)  # another request got there first

    with pytest.raises(RefreshTokenReusedError):
        await lifecycle.rotate(session, "manager", DEFAULT_HOTEL_ID)

    assert next(iter(sessions.sessions.values())).revoked_at is not None


# --- Refresh refusals ---


async def test_refresh_rejects_an_access_token(login_user, refresh_session):
    tokens = (await logged_in(login_user)).tokens

    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(tokens.access_token)


async def test_an_access_token_decoder_rejects_a_refresh_token(login_user, decode_access_token):
    tokens = (await logged_in(login_user)).tokens

    with pytest.raises(InvalidSessionError):
        decode_access_token.execute(tokens.refresh_token)


async def test_refresh_rejects_garbage(refresh_session):
    with pytest.raises(InvalidSessionError):
        await refresh_session.execute("garbage")


async def test_refresh_fails_after_logout(login_user, refresh_session, lifecycle, sessions):
    tokens = (await logged_in(login_user)).tokens
    await lifecycle.revoke(next(iter(sessions.sessions.values())))

    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(tokens.refresh_token)


async def test_refresh_fails_after_the_idle_timeout(login_user, refresh_session, clock):
    tokens = (await logged_in(login_user)).tokens
    clock.advance(HOTEL_POLICY.idle_timeout)

    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(tokens.refresh_token)


async def test_refresh_keeps_a_working_session_alive_up_to_the_absolute_lifetime(
    login_user, refresh_session, clock
):
    refresh_token = (await logged_in(login_user)).tokens.refresh_token
    for _ in range(3):  # 3 x 4 h = 12 h minus the last step
        clock.advance(timedelta(hours=3, minutes=59))
        refresh_token = (await refresh_session.execute(refresh_token)).tokens.refresh_token
    clock.advance(timedelta(hours=1))  # past 12 h in total

    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(refresh_token)


async def test_refresh_token_expires_with_the_session(login_user, lifecycle, clock):
    tokens = (await logged_in(login_user)).tokens
    clock.advance(HOTEL_POLICY.max_lifetime)

    with pytest.raises(InvalidSessionError):
        lifecycle.decode_refresh_token(tokens.refresh_token)


async def test_refresh_fails_when_the_user_was_deactivated(
    login_user, refresh_session, users, manager
):
    tokens = (await logged_in(login_user)).tokens
    users.deactivate(manager.id)

    with pytest.raises(InvalidSessionError):
        await refresh_session.execute(tokens.refresh_token)


@pytest.mark.parametrize("status", [HotelStatus.SUSPENDED, HotelStatus.CANCELLED])
async def test_refresh_fails_when_the_hotel_is_unavailable(
    login_user, refresh_session, hotels, sessions, status
):
    tokens = (await logged_in(login_user)).tokens
    hotels.status = status

    with pytest.raises(HotelUnavailableError):
        await refresh_session.execute(tokens.refresh_token)

    # Nothing was rotated: when the hotel is reactivated the same refresh token still works.
    hotels.status = HotelStatus.ACTIVE
    await refresh_session.execute(tokens.refresh_token)


# --- Platform sessions (the same lifecycle, other repository and token types) ---


async def test_platform_sessions_rotate_and_detect_reuse(platform_lifecycle, platform_sessions):
    opened = await platform_lifecycle.open(
        owner_id=5, role="super_admin", hotel_id=None, user_agent=None, ip_address=None
    )
    old_refresh = opened.tokens.refresh_token

    claims = platform_lifecycle.decode_refresh_token(old_refresh)
    assert (claims.token_type, claims.hotel_id) == (TokenType.PLATFORM_REFRESH, None)
    session = await platform_lifecycle.load_for_refresh(claims, old_refresh)
    new_tokens = await platform_lifecycle.rotate(session, "super_admin", None)

    with pytest.raises(RefreshTokenReusedError):
        await platform_lifecycle.load_for_refresh(claims, old_refresh)
    assert platform_sessions.sessions[opened.session.id].revoked_at is not None
    assert new_tokens.refresh_token != old_refresh


async def test_platform_idle_timeout_is_30_minutes(platform_lifecycle, clock):
    opened = await platform_lifecycle.open(5, "support", None, None, None)
    claims = platform_lifecycle.decode_access_token(opened.tokens.access_token)

    clock.advance(timedelta(minutes=14))
    await platform_lifecycle.load_for_access(claims)
    clock.advance(PLATFORM_POLICY.idle_timeout)
    with pytest.raises(InvalidSessionError):
        await platform_lifecycle.load_for_access(claims)


async def test_platform_tokens_do_not_work_in_the_hotel_lifecycle(platform_lifecycle, lifecycle):
    opened = await platform_lifecycle.open(5, "super_admin", None, None, None)

    with pytest.raises(InvalidSessionError):
        lifecycle.decode_access_token(opened.tokens.access_token)
    with pytest.raises(InvalidSessionError):
        lifecycle.decode_refresh_token(opened.tokens.refresh_token)


async def test_hotel_tokens_do_not_work_in_the_platform_lifecycle(login_user, platform_lifecycle):
    tokens = (await logged_in(login_user)).tokens

    with pytest.raises(InvalidSessionError):
        platform_lifecycle.decode_access_token(tokens.access_token)
    with pytest.raises(InvalidSessionError):
        platform_lifecycle.decode_refresh_token(tokens.refresh_token)


# --- RevokeAllSessions ---


async def test_revoke_all_closes_every_open_session_of_the_user(
    login_user, revoke_all_sessions, manager, sessions, decode_access_token, authenticate_session
):
    first = (await logged_in(login_user)).tokens
    await logged_in(login_user)
    await logged_in(login_user)

    closed = await revoke_all_sessions.execute(manager.id)

    assert closed == 3
    assert all(s.revoked_at is not None for s in sessions.sessions.values())
    with pytest.raises(InvalidSessionError):
        await authenticate_session.execute(decode_access_token.execute(first.access_token))


async def test_revoke_all_does_not_touch_other_users_and_ignores_closed_sessions(
    login_user, revoke_all_sessions, manager, sessions
):
    await logged_in(login_user)
    await logged_in(login_user)
    other_user_session = await sessions.add(
        NewSession(
            owner_id=manager.id + 100,
            refresh_token_hash="h",
            created_at=sessions.sessions[1].created_at,
            expires_at=sessions.sessions[1].expires_at,
        )
    )
    await revoke_all_sessions.execute(manager.id)

    assert await revoke_all_sessions.execute(manager.id) == 0
    assert sessions.sessions[other_user_session.id].revoked_at is None


async def test_revoke_all_works_for_platform_users(clock, platform_lifecycle, platform_sessions):
    await platform_lifecycle.open(5, "support", None, None, None)
    await platform_lifecycle.open(5, "support", None, None, None)
    await platform_lifecycle.open(6, "support", None, None, None)

    assert await RevokeAllSessions(platform_sessions, clock).execute(5) == 2
    assert [s.revoked_at is None for s in platform_sessions.sessions.values()] == [
        False,
        False,
        True,
    ]
