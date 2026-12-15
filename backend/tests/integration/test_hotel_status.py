import httpx
import pytest
from sqlalchemy import text

from tests.integration.conftest import (
    PASSWORD,
    REFRESH_COOKIE,
    CreateUser,
    bearer,
    login_with_refresh_token,
)

HOTEL_UNAVAILABLE = {
    "code": "hotel_unavailable",
    "message": "Hotel suspendido, contacta a StaySync",
    "details": None,
}


async def set_hotel_status(session_factory, hotel_id: int, status: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = CAST(:status AS hotel_status) WHERE id = :id"),
            {"status": status, "id": hotel_id},
        )


@pytest.mark.parametrize("status", ["suspended", "cancelled"])
async def test_login_to_an_unavailable_hotel_is_a_403(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id, status
):
    await create_user()
    await set_hotel_status(session_factory, hotel_id, status)

    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )

    assert response.status_code == 403
    assert response.json() == HOTEL_UNAVAILABLE
    assert "set-cookie" not in response.headers
    async with session_factory() as session:
        assert (await session.execute(text("SELECT count(*) FROM user_sessions"))).scalar_one() == 0


async def test_a_wrong_password_does_not_reveal_that_the_hotel_is_suspended(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id
):
    await create_user()
    await set_hotel_status(session_factory, hotel_id, "suspended")

    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": "incorrecta"}
    )

    assert response.status_code == 401
    assert response.json()["code"] == "invalid_credentials"


@pytest.mark.parametrize("status", ["suspended", "cancelled"])
async def test_an_open_session_is_closed_at_once_when_the_hotel_is_suspended(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id, status
):
    await create_user()
    access_token, _ = await login_with_refresh_token(client)
    assert (await client.get("/api/auth/me", headers=bearer(access_token))).status_code == 200

    await set_hotel_status(session_factory, hotel_id, status)

    # The very same access token (still valid for minutes) is refused on the next request.
    response = await client.get("/api/auth/me", headers=bearer(access_token))
    assert response.status_code == 403
    assert response.json() == HOTEL_UNAVAILABLE


async def test_refresh_is_refused_and_the_cookie_cleared_when_the_hotel_is_suspended(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id
):
    await create_user()
    await login_with_refresh_token(client)
    await set_hotel_status(session_factory, hotel_id, "suspended")

    response = await client.post("/api/auth/refresh")

    assert response.status_code == 403
    assert response.json() == HOTEL_UNAVAILABLE
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith(f"{REFRESH_COOKIE}=") and "max-age=0" in cookie


async def test_reactivating_the_hotel_restores_the_session(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id
):
    await create_user()
    access_token, _ = await login_with_refresh_token(client)
    await set_hotel_status(session_factory, hotel_id, "suspended")
    assert (await client.get("/api/auth/me", headers=bearer(access_token))).status_code == 403

    await set_hotel_status(session_factory, hotel_id, "active")

    assert (await client.get("/api/auth/me", headers=bearer(access_token))).status_code == 200


async def test_a_trial_hotel_works(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, hotel_id
):
    await create_user()
    await set_hotel_status(session_factory, hotel_id, "trial")

    access_token, _ = await login_with_refresh_token(client)

    assert (await client.get("/api/auth/me", headers=bearer(access_token))).status_code == 200


async def test_suspending_one_hotel_leaves_the_other_working(
    client: httpx.AsyncClient, create_user: CreateUser, create_hotel, session_factory, hotel_id
):
    await create_user(email="ana@hotel.mx")
    other_hotel = await create_hotel("Otro Hotel", "otro-hotel")
    await create_user(email="beto@otro.mx", hotel=other_hotel)
    other_token, _ = await login_with_refresh_token(client, "beto@otro.mx")

    await set_hotel_status(session_factory, hotel_id, "suspended")

    assert (await client.get("/api/auth/me", headers=bearer(other_token))).status_code == 200
