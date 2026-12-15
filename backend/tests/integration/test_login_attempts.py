from datetime import timedelta

import httpx
from sqlalchemy import text

from backend.api.main import create_app
from tests.integration.conftest import PASSWORD, CreateUser

TOO_MANY = "Demasiados intentos. Intenta de nuevo en 15 minutos."


async def attempt(client: httpx.AsyncClient, password: str, email: str = "ana@hotel.mx"):
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def stored_attempts(session_factory) -> list:
    async with session_factory() as session:
        return list(
            (
                await session.execute(
                    text("SELECT scope, email, ip_address, attempted_at FROM login_attempts")
                )
            ).all()
        )


async def block(client: httpx.AsyncClient, email: str = "ana@hotel.mx") -> None:
    for _ in range(5):
        assert (await attempt(client, "incorrecta", email)).status_code == 401


async def test_the_sixth_attempt_is_a_429_with_the_wait_in_minutes(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    await block(client)

    response = await attempt(client, PASSWORD)  # even the right password is refused

    assert response.status_code == 429
    assert response.json() == {
        "code": "too_many_attempts",
        "message": TOO_MANY,
        "details": {"retry_after_seconds": 900},
    }
    assert response.headers["retry-after"] == "900"
    assert "set-cookie" not in response.headers


async def test_failed_attempts_are_stored_in_postgresql(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, clock
):
    await create_user()

    await attempt(client, "incorrecta", " Ana@Hotel.MX ")

    [row] = await stored_attempts(session_factory)
    assert row.scope == "hotel"
    assert row.email == "ana@hotel.mx"
    assert row.ip_address is not None
    assert row.attempted_at == clock.now()


async def test_the_limit_is_shared_by_every_api_process(
    app, client: httpx.AsyncClient, create_user: CreateUser, app_session_factory, clock
):
    from backend.api import dependencies

    await create_user()
    await block(client)

    other_process = create_app()
    other_process.dependency_overrides[dependencies.get_session_factory] = lambda: (
        app_session_factory
    )
    other_process.dependency_overrides[dependencies.get_clock] = lambda: clock
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=other_process), base_url="http://test"
    ) as other_client:
        response = await attempt(other_client, PASSWORD)

    assert response.status_code == 429


async def test_the_wait_shrinks_as_time_passes(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await block(client)
    clock.advance(timedelta(minutes=10, seconds=1))

    response = await attempt(client, PASSWORD)

    assert response.status_code == 429
    assert response.json()["message"] == "Demasiados intentos. Intenta de nuevo en 5 minutos."


async def test_the_last_minute_is_singular(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await block(client)
    clock.advance(timedelta(minutes=14, seconds=30))

    response = await attempt(client, PASSWORD)

    assert response.json()["message"] == "Demasiados intentos. Intenta de nuevo en 1 minuto."


async def test_after_the_window_the_user_can_log_in_again(
    client: httpx.AsyncClient, create_user: CreateUser, clock
):
    await create_user()
    await block(client)
    clock.advance(timedelta(minutes=15))

    assert (await attempt(client, PASSWORD)).status_code == 200


async def test_a_successful_login_deletes_the_failures_of_that_key(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user()
    await create_user(email="otro@hotel.mx")
    await attempt(client, "incorrecta")
    await attempt(client, "incorrecta")
    await attempt(client, "incorrecta", "otro@hotel.mx")

    assert (await attempt(client, PASSWORD)).status_code == 200

    assert [row.email for row in await stored_attempts(session_factory)] == ["otro@hotel.mx"]


async def test_other_emails_are_not_blocked(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    await create_user(email="otro@hotel.mx")
    await block(client)

    assert (await attempt(client, PASSWORD, "otro@hotel.mx")).status_code == 200


async def test_unknown_emails_are_limited_too(client: httpx.AsyncClient):
    await block(client, "nadie@hotel.mx")

    assert (await attempt(client, PASSWORD, "nadie@hotel.mx")).status_code == 429


async def test_each_failure_deletes_attempts_older_than_24_hours(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, clock
):
    await create_user()
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO login_attempts (scope, email, attempted_at) VALUES "
                "('platform', 'viejo@staysync.dev', :old), ('platform', 'reciente@staysync.dev', :recent)"
            ),
            {
                "old": clock.now() - timedelta(hours=24, minutes=1),
                "recent": clock.now() - timedelta(hours=23),
            },
        )

    await attempt(client, "incorrecta")

    emails = sorted(row.email for row in await stored_attempts(session_factory))
    assert emails == ["ana@hotel.mx", "reciente@staysync.dev"]


async def test_platform_attempts_do_not_block_the_hotel_login(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, clock
):
    await create_user()
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO login_attempts (scope, email, ip_address, attempted_at) "
                "SELECT 'platform', 'ana@hotel.mx', '127.0.0.1', :now FROM generate_series(1, 10)"
            ),
            {"now": clock.now()},
        )

    assert (await attempt(client, PASSWORD)).status_code == 200
