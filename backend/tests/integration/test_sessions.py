from datetime import timedelta

import httpx
from sqlalchemy import text

from tests.integration.conftest import CreateUser, bearer, login

INVALID_SESSION = {
    "code": "unauthenticated",
    "message": "Tu sesión no es válida o ha expirado",
    "details": None,
}


def assert_invalid_session(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.json() == INVALID_SESSION
    assert response.headers["www-authenticate"] == "Bearer"


async def test_valid_token_authenticates_the_user(
    client: httpx.AsyncClient, create_user: CreateUser
):
    user_id = await create_user()
    token = await login(client)

    response = await client.get("/api/auth/me", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["id"] == user_id


async def test_request_without_token_is_rejected(client: httpx.AsyncClient):
    assert_invalid_session(await client.get("/api/auth/me"))


async def test_unknown_token_is_rejected(client: httpx.AsyncClient):
    assert_invalid_session(await client.get("/api/auth/me", headers=bearer("never-issued")))


async def test_non_bearer_authorization_is_rejected(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    token = await login(client)

    response = await client.get("/api/auth/me", headers={"Authorization": f"Basic {token}"})

    assert_invalid_session(response)


async def test_deactivated_user_with_open_session_is_rejected(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    user_id = await create_user()
    token = await login(client)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE users SET is_active = false WHERE id = :id"), {"id": user_id}
        )

    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_session_expires_after_30_minutes_of_inactivity(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    token = await login(client)
    clock.advance(timedelta(minutes=31))

    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_activity_extends_the_session(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    token = await login(client)

    clock.advance(timedelta(minutes=20))
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    clock.advance(timedelta(minutes=20))
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200


async def test_session_expires_after_12_hours_even_if_active(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    token = await login(client)

    for _ in range(24):  # stay active for 11 h 36 min
        clock.advance(timedelta(minutes=29))
        assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    clock.advance(timedelta(minutes=29))

    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_multiple_sessions_are_independent(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    computer_token = await login(client)
    phone_token = await login(client)

    assert computer_token != phone_token
    for token in (computer_token, phone_token):
        assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200


async def test_logout_invalidates_the_token(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    token = await login(client)

    response = await client.post("/api/auth/logout", headers=bearer(token))

    assert response.status_code == 204
    assert response.content == b""
    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_logout_keeps_other_sessions_active(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    computer_token = await login(client)
    phone_token = await login(client)

    await client.post("/api/auth/logout", headers=bearer(phone_token))

    assert (await client.get("/api/auth/me", headers=bearer(computer_token))).status_code == 200
    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(phone_token)))


async def test_logout_without_session_is_rejected(client: httpx.AsyncClient):
    assert_invalid_session(await client.post("/api/auth/logout"))


async def test_logout_twice_is_rejected_the_second_time(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    token = await login(client)
    await client.post("/api/auth/logout", headers=bearer(token))

    assert_invalid_session(await client.post("/api/auth/logout", headers=bearer(token)))
