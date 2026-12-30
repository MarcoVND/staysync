"""Login and session of the StaySync panel (HU-34)."""

from datetime import timedelta

import pytest

from tests.integration.conftest import PASSWORD, bearer, login
from tests.integration.platform_helpers import (
    API,
    PLATFORM_COOKIE,
    PLATFORM_PASSWORD,
    add_member,
    audit_actions,
    code_for,
    fetch_all,
    platform_login,
    sign_in,
    wrong_code,
)


async def test_support_without_second_factor_signs_in(client, session_factory):
    member_id = await add_member(session_factory)

    response = await platform_login(client, " Sofia@StaySync.mx ")

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "authenticated"
    assert body["idle_timeout"] == 30 * 60
    assert body["user"] == {
        "id": member_id,
        "full_name": "Sofía Ruiz",
        "email": "sofia@staysync.mx",
        "role": "support",
        "mfa_enabled": False,
        "modules": ["hotel_list", "manager_invitations", "support_access"],
    }
    assert response.headers["cache-control"] == "no-store"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{PLATFORM_COOKIE}=")
    assert "HttpOnly" in cookie and "Path=/api/plataforma/auth" in cookie
    rows = await fetch_all(
        session_factory,
        "SELECT platform_user_id, action, entity_type, entity_id FROM platform_audit_logs",
    )
    assert [tuple(row) for row in rows] == [(member_id, "login", "platform_user", member_id)]
    (user,) = await fetch_all(session_factory, "SELECT last_login_at FROM platform_users")
    assert user.last_login_at is not None


@pytest.mark.parametrize(
    ("member", "email", "password"),
    [
        ({}, "sofia@staysync.mx", "otra-contraseña"),
        ({}, "nadie@staysync.mx", PLATFORM_PASSWORD),
        ({"is_active": False}, "sofia@staysync.mx", PLATFORM_PASSWORD),
        ({"password": None}, "sofia@staysync.mx", PLATFORM_PASSWORD),
    ],
)
async def test_every_wrong_login_answers_the_same(client, session_factory, member, email, password):
    await add_member(session_factory, **member)

    response = await platform_login(client, email, password)

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"
    assert response.json()["message"] == "Correo o contraseña incorrectos"
    assert await audit_actions(session_factory) == []


async def test_hotel_and_panel_accounts_never_cross(client, session_factory, create_user, clock):
    await create_user(email="gerente@hotel.mx")
    await add_member(session_factory)

    assert (await platform_login(client, "gerente@hotel.mx", PASSWORD)).status_code == 401
    hotel_login = await client.post(
        "/api/auth/login", json={"email": "sofia@staysync.mx", "password": PLATFORM_PASSWORD}
    )
    assert hotel_login.status_code == 401

    hotel_token = await login(client, "gerente@hotel.mx")
    panel_headers = await sign_in(client, clock)
    assert (await client.get(f"{API}/auth/me", headers=bearer(hotel_token))).status_code == 401
    assert (await client.get("/api/auth/me", headers=panel_headers)).status_code == 401
    assert (await client.get("/api/reservaciones", headers=panel_headers)).status_code == 401


async def test_the_second_factor_is_asked_after_the_password(client, session_factory, clock):
    await add_member(session_factory, role="super_admin", mfa=True)

    first = await platform_login(client)

    assert first.json()["status"] == "mfa_required"
    assert first.json()["expires_in"] == 300
    assert "set-cookie" not in first.headers
    assert await fetch_all(session_factory, "SELECT 1 FROM platform_sessions") == []

    second = await client.post(
        f"{API}/auth/mfa", json={"mfa_token": first.json()["mfa_token"], "code": code_for(clock)}
    )
    assert second.status_code == 200
    assert second.json()["user"]["modules"][-1] == "platform_audit"
    assert PLATFORM_COOKIE in second.cookies


async def test_the_temporary_token_only_serves_to_send_the_code(client, session_factory):
    await add_member(session_factory, role="super_admin", mfa=True)
    headers = bearer((await platform_login(client)).json()["mfa_token"])

    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401
    assert (await client.post(f"{API}/mfa/configurar", headers=headers)).status_code == 401


async def test_the_temporary_token_lasts_five_minutes(client, session_factory, clock):
    await add_member(session_factory, mfa=True)
    token = (await platform_login(client)).json()["mfa_token"]
    clock.advance(timedelta(minutes=5))

    response = await client.post(
        f"{API}/auth/mfa", json={"mfa_token": token, "code": code_for(clock)}
    )

    assert response.status_code == 401


async def test_a_code_works_only_once(client, session_factory, clock):
    await add_member(session_factory, mfa=True)
    await sign_in(client, clock)
    token = (await platform_login(client)).json()["mfa_token"]

    replay = await client.post(
        f"{API}/auth/mfa", json={"mfa_token": token, "code": code_for(clock)}
    )

    assert replay.status_code == 422
    assert "code" in replay.json()["details"]
    clock.advance(timedelta(seconds=30))
    fresh = await client.post(f"{API}/auth/mfa", json={"mfa_token": token, "code": code_for(clock)})
    assert fresh.status_code == 200


async def test_wrong_codes_are_limited_even_if_the_password_is_typed_again(
    client, session_factory, clock
):
    await add_member(session_factory, mfa=True)
    for _ in range(5):
        token = (await platform_login(client)).json()["mfa_token"]
        response = await client.post(
            f"{API}/auth/mfa", json={"mfa_token": token, "code": wrong_code(clock)}
        )
        assert response.status_code == 422

    token = (await platform_login(client)).json()["mfa_token"]
    blocked = await client.post(
        f"{API}/auth/mfa", json={"mfa_token": token, "code": code_for(clock)}
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "too_many_attempts"

    clock.advance(timedelta(minutes=15, seconds=1))
    await sign_in(client, clock)


async def test_the_sixth_wrong_password_is_refused(client, session_factory, create_user):
    await add_member(session_factory)
    for _ in range(5):
        assert (await platform_login(client, password="mala-mala-mala")).status_code == 401

    assert (await platform_login(client)).status_code == 429
    # The hotels app counts on its own.
    await create_user(email="sofia@staysync.mx")
    await login(client, "sofia@staysync.mx")


async def test_the_session_expires_after_30_idle_minutes(client, session_factory, clock):
    await add_member(session_factory)
    await sign_in(client, clock)
    clock.advance(timedelta(minutes=29))
    renewed = await client.post(f"{API}/auth/refresh")
    assert renewed.status_code == 200

    clock.advance(timedelta(minutes=30))

    expired = await client.post(f"{API}/auth/refresh")
    assert expired.status_code == 401
    assert expired.json()["code"] == "session_expired"


async def test_a_reused_refresh_token_closes_the_session(client, session_factory, clock):
    await add_member(session_factory)
    old = (await platform_login(client)).cookies[PLATFORM_COOKIE]
    renewed = await client.post(f"{API}/auth/refresh")
    headers = bearer(renewed.json()["access_token"])
    client.cookies.clear()

    reused = await client.post(
        f"{API}/auth/refresh", headers={"Cookie": f"{PLATFORM_COOKIE}={old}"}
    )

    assert reused.status_code == 401
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401


async def test_logout_closes_the_session(client, session_factory, clock):
    await add_member(session_factory)
    headers = await sign_in(client, clock)

    assert (await client.post(f"{API}/auth/logout", headers=headers)).status_code == 204
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401


@pytest.mark.parametrize(
    "change", ["is_active = false", "role = 'super_admin'"], ids=["deactivated", "without_factor"]
)
async def test_an_open_session_stops_when_the_member_cannot_continue(
    client, session_factory, clock, change
):
    from sqlalchemy import text

    await add_member(session_factory)
    headers = await sign_in(client, clock)
    async with session_factory() as session, session.begin():
        await session.execute(text(f"UPDATE platform_users SET {change}"))

    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
