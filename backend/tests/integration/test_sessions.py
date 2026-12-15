from datetime import timedelta

import httpx
from sqlalchemy import text

from tests.integration.conftest import CreateUser, bearer, login

INVALID_SESSION = {
    "code": "session_expired",
    "message": "Tu sesión expiró",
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


async def test_access_token_expires_after_15_minutes(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    token = await login(client)
    clock.advance(timedelta(minutes=14))
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    clock.advance(timedelta(minutes=1))

    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_session_survives_just_under_8_hours_of_inactivity(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await login(client)
    clock.advance(timedelta(hours=7, minutes=59))

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 200
    token = response.json()["access_token"]
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200


async def test_session_expires_after_8_hours_of_inactivity(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await login(client)
    clock.advance(timedelta(hours=8))

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 401
    assert response.json() == INVALID_SESSION


async def test_an_idle_session_rejects_its_still_valid_access_token(
    client: httpx.AsyncClient, create_user: CreateUser, clock, session_factory
):
    await create_user()
    token = await login(client)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE user_sessions SET last_activity_at = :moment"),
            {"moment": clock.now() - timedelta(hours=8)},
        )

    assert_invalid_session(await client.get("/api/auth/me", headers=bearer(token)))


async def test_every_authenticated_request_updates_the_last_activity(
    client: httpx.AsyncClient, create_user: CreateUser, clock, session_factory
):
    await create_user()
    token = await login(client)
    clock.advance(timedelta(minutes=10))

    await client.get("/api/auth/me", headers=bearer(token))

    async with session_factory() as session:
        last_activity = (
            await session.execute(text("SELECT last_activity_at FROM user_sessions"))
        ).scalar_one()
    assert last_activity == clock.now()


async def test_session_expires_after_12_hours_even_if_active(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await login(client)

    for _ in range(11):  # an hour apart, always refreshing: 11 h of activity
        clock.advance(timedelta(hours=1))
        refreshed = await client.post("/api/auth/refresh")
        assert refreshed.status_code == 200
    token = refreshed.json()["access_token"]
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    clock.advance(timedelta(hours=1, minutes=1))  # 12 h 1 min after login

    assert (await client.post("/api/auth/refresh")).status_code == 401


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
