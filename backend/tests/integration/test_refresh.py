import asyncio

import httpx
from sqlalchemy import text

from tests.integration.conftest import (
    REFRESH_COOKIE,
    CreateUser,
    bearer,
    login_with_refresh_token,
)

SESSION_EXPIRED = {"code": "session_expired", "message": "Tu sesión expiró", "details": None}


def set_refresh_cookie(client: httpx.AsyncClient, value: str) -> None:
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, value)


async def revoked_sessions(session_factory) -> int:
    async with session_factory() as session:
        return (
            await session.execute(
                text("SELECT count(*) FROM user_sessions WHERE revoked_at IS NOT NULL")
            )
        ).scalar_one()


async def test_refresh_returns_new_tokens_and_a_rotated_cookie(
    client: httpx.AsyncClient, create_user: CreateUser, hotel_id
):
    user_id = await create_user()
    access_token, old_refresh = await login_with_refresh_token(client)

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 15 * 60
    assert body["access_token"] != access_token
    assert body["user"]["id"] == user_id
    assert body["user"]["hotel_name"] == "Hotel Test"
    assert response.cookies[REFRESH_COOKIE] != old_refresh
    assert "refresh" not in response.text
    me = await client.get("/api/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200 and me.json()["id"] == user_id


async def test_refresh_without_the_cookie_is_a_session_expired(client: httpx.AsyncClient):
    response = await client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json() == SESSION_EXPIRED


async def test_refresh_ignores_the_authorization_header(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    access_token, _ = await login_with_refresh_token(client)
    client.cookies.clear()

    response = await client.post("/api/auth/refresh", headers=bearer(access_token))

    assert response.status_code == 401


async def test_a_reused_refresh_token_revokes_the_whole_session(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user()
    _, old_refresh = await login_with_refresh_token(client)
    rotated = await client.post("/api/auth/refresh")
    new_access, new_refresh = rotated.json()["access_token"], rotated.cookies[REFRESH_COOKIE]

    set_refresh_cookie(client, old_refresh)
    reuse = await client.post("/api/auth/refresh")

    assert reuse.status_code == 401
    assert reuse.json() == SESSION_EXPIRED
    assert "max-age=0" in reuse.headers["set-cookie"].lower()  # the cookie is cleared
    assert await revoked_sessions(session_factory) == 1  # committed despite the 401
    # The newest tokens died with the session.
    assert (await client.get("/api/auth/me", headers=bearer(new_access))).status_code == 401
    set_refresh_cookie(client, new_refresh)
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_reuse_does_not_close_the_other_sessions_of_the_user(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user()
    _, computer_refresh = await login_with_refresh_token(client)
    phone_access, phone_refresh = await login_with_refresh_token(client)
    set_refresh_cookie(client, computer_refresh)
    await client.post("/api/auth/refresh")  # rotates the computer's token
    set_refresh_cookie(client, computer_refresh)
    assert (await client.post("/api/auth/refresh")).status_code == 401  # reuse

    assert await revoked_sessions(session_factory) == 1
    assert (await client.get("/api/auth/me", headers=bearer(phone_access))).status_code == 200
    set_refresh_cookie(client, phone_refresh)
    assert (await client.post("/api/auth/refresh")).status_code == 200


async def test_two_simultaneous_refreshes_with_the_same_token_cannot_both_win(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, app
):
    await create_user()
    _, refresh_token = await login_with_refresh_token(client)

    async def refresh() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as other:
            set_refresh_cookie(other, refresh_token)
            return await other.post("/api/auth/refresh")

    responses = await asyncio.gather(refresh(), refresh())

    assert sorted(response.status_code for response in responses) == [200, 401]
    assert await revoked_sessions(session_factory) == 1


async def test_an_access_token_is_not_a_refresh_token(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    access_token, refresh_token = await login_with_refresh_token(client)

    set_refresh_cookie(client, access_token)
    assert (await client.post("/api/auth/refresh")).status_code == 401
    # ...and a refresh token is not an access token.
    assert (await client.get("/api/auth/me", headers=bearer(refresh_token))).status_code == 401


async def test_garbage_in_the_cookie_is_a_session_expired(client: httpx.AsyncClient):
    set_refresh_cookie(client, "garbage")

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json() == SESSION_EXPIRED


async def test_refresh_fails_after_logout(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    access_token, refresh_token = await login_with_refresh_token(client)
    await client.post("/api/auth/logout", headers=bearer(access_token))

    set_refresh_cookie(client, refresh_token)
    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_logout_clears_the_cookie(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    access_token, _ = await login_with_refresh_token(client)

    response = await client.post("/api/auth/logout", headers=bearer(access_token))

    assert response.status_code == 204
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{REFRESH_COOKIE}=") and "max-age=0" in cookie
    assert "path=/api/auth" in cookie


async def test_refresh_fails_for_a_deactivated_user(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    user_id = await create_user()
    await login_with_refresh_token(client)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE users SET is_active = false WHERE id = :id"), {"id": user_id}
        )

    assert (await client.post("/api/auth/refresh")).status_code == 401


async def test_the_refresh_token_names_its_hotel_and_cannot_reach_another(
    client: httpx.AsyncClient, create_user: CreateUser, create_hotel, session_factory
):
    """The signed `hid` picks the hotel: a session id of hotel A is invisible from hotel B's context."""
    await create_user(email="ana@hotel.mx")
    other_hotel = await create_hotel("Otro Hotel", "otro-hotel")
    await create_user(email="beto@otro.mx", hotel=other_hotel)
    _, ana_refresh = await login_with_refresh_token(client, "ana@hotel.mx")
    await login_with_refresh_token(client, "beto@otro.mx")

    set_refresh_cookie(client, ana_refresh)
    response = await client.post("/api/auth/refresh")

    assert response.status_code == 200
    assert response.json()["user"]["email"] == "ana@hotel.mx"
    assert response.json()["user"]["hotel_name"] == "Hotel Test"
