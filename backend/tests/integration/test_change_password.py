"""HU-44: a signed-in user changes their own password, with the real database."""

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import (
    PASSWORD,
    REFRESH_COOKIE,
    CreateLocation,
    CreateUser,
    bearer,
    login,
    login_with_refresh_token,
)

SessionFactory = async_sessionmaker[AsyncSession]
CHANGE_URL = "/api/auth/password/change"
NEW_PASSWORD = "NuevaClave2026"
WRONG_MESSAGE = "La contraseña actual no es correcta"
SAME_MESSAGE = "La nueva contraseña debe ser distinta de la actual"
SHORT_MESSAGE = "La contraseña debe tener al menos 10 caracteres"


async def rows(session_factory: SessionFactory, query: str) -> list:
    async with session_factory() as session:
        return list((await session.execute(text(query))).mappings())


async def change(
    client: httpx.AsyncClient,
    token: str,
    current_password: str = PASSWORD,
    new_password: str = NEW_PASSWORD,
) -> httpx.Response:
    return await client.post(
        CHANGE_URL,
        json={"current_password": current_password, "new_password": new_password},
        headers=bearer(token),
    )


async def refresh_with(client: httpx.AsyncClient, refresh_token: str) -> httpx.Response:
    client.cookies.clear()
    client.cookies.set(REFRESH_COOKIE, refresh_token)
    return await client.post("/api/auth/refresh")


async def test_changing_the_password_closes_the_other_sessions_and_keeps_the_current_one(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    other_access, other_refresh = await login_with_refresh_token(client)
    current_access, current_refresh = await login_with_refresh_token(client)

    response = await change(client, current_access)

    assert response.status_code == 204
    assert response.content == b""
    assert (await client.get("/api/auth/me", headers=bearer(other_access))).status_code == 401
    assert (await refresh_with(client, other_refresh)).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(current_access))).status_code == 200
    assert (await refresh_with(client, current_refresh)).status_code == 200


async def test_the_old_password_stops_working_and_the_new_one_logs_in(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    token = await login(client)

    await change(client, token)

    old = await client.post("/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD})
    assert old.status_code == 401
    await login(client, password=NEW_PASSWORD)


async def test_a_wrong_current_password_is_422_next_to_the_field_and_changes_nothing(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await login(client)
    other_access = await login(client)

    response = await change(client, token, current_password="incorrecta")

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["details"] == {"current_password": [WRONG_MESSAGE]}
    assert (await client.get("/api/auth/me", headers=bearer(other_access))).status_code == 200
    assert await rows(session_factory, "SELECT * FROM email_notifications") == []
    assert await rows(session_factory, "SELECT * FROM audit_logs") == []
    await login(client)


async def test_wrong_current_passwords_count_and_the_limit_blocks_without_checking(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await login(client)

    attempts = [await change(client, token, current_password="incorrecta") for _ in range(5)]
    blocked = await change(client, token)  # the right password, but the limit was reached

    assert [r.status_code for r in attempts] == [422] * 5
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "too_many_attempts"
    assert int(blocked.headers["retry-after"]) > 0
    assert blocked.json()["details"]["retry_after_seconds"] > 0
    [stored] = await rows(
        session_factory, "SELECT count(*) AS total FROM login_attempts WHERE email LIKE 'change-%'"
    )
    assert stored["total"] == 5
    # The password was not changed, and the login of the account is not blocked by this limit.
    await login(client)


async def test_the_change_password_limit_does_not_block_the_login_of_the_account(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    token = await login(client)

    for _ in range(6):
        await change(client, token, current_password="incorrecta")

    await login(client)


async def test_a_successful_change_clears_the_failed_attempts(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await login(client)
    await change(client, token, current_password="incorrecta")

    assert (await change(client, token)).status_code == 204

    assert await rows(session_factory, "SELECT * FROM login_attempts") == []


async def test_the_new_password_equal_to_the_current_one_is_422(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user()
    token = await login(client)

    response = await change(client, token, new_password=PASSWORD)

    assert response.status_code == 422
    assert response.json()["details"] == {"new_password": [SAME_MESSAGE]}


async def test_a_short_new_password_is_422(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    token = await login(client)

    response = await change(client, token, new_password="Corta123")

    assert response.status_code == 422
    assert response.json()["details"] == {"new_password": [SHORT_MESSAGE]}
    await login(client)


async def test_a_body_without_fields_is_422(client: httpx.AsyncClient, create_user: CreateUser):
    await create_user()
    token = await login(client)

    response = await client.post(CHANGE_URL, json={}, headers=bearer(token))

    assert response.status_code == 422


async def test_the_password_changed_email_is_queued_for_the_user(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    user_id = await create_user()
    token = await login(client)

    await change(client, token)

    [email] = await rows(
        session_factory, "SELECT * FROM email_notifications WHERE type = 'password_changed'"
    )
    assert email["recipient_email"] == "ana@hotel.mx"
    assert email["user_id"] == user_id
    assert email["template_data"]["full_name"] == "Ana López"
    assert email["template_data"]["changed_at"]
    assert NEW_PASSWORD not in str(dict(email))
    assert PASSWORD not in str(dict(email))


async def test_the_audit_entry_has_no_passwords_or_hashes(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    user_id = await create_user()
    token = await login(client)
    await login(client)

    await change(client, token)

    [entry] = await rows(session_factory, "SELECT * FROM audit_logs")
    assert entry["action"] == "password_changed"
    assert entry["entity_type"] == "user"
    assert entry["entity_id"] == user_id
    assert entry["user_id"] == user_id
    assert entry["ip_address"] is not None
    assert entry["new_values"] == {"other_sessions_closed": 1}
    [user] = await rows(session_factory, "SELECT password_hash FROM users")
    dumped = str(dict(entry))
    assert NEW_PASSWORD not in dumped
    assert PASSWORD not in dumped
    assert user["password_hash"] not in dumped


async def test_without_a_session_the_change_is_401(client: httpx.AsyncClient):
    response = await client.post(
        CHANGE_URL, json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}
    )

    assert response.status_code == 401
    assert response.json()["code"] == "session_expired"


@pytest.mark.parametrize("role", list(UserRole))
async def test_every_hotel_role_can_change_its_password(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
):
    location_id = await create_location()
    await create_user(email="usuario@hotel.mx", role=role, location_id=location_id)
    token = await login(client, "usuario@hotel.mx")

    response = await change(client, token)

    assert response.status_code == 204
    await login(client, "usuario@hotel.mx", NEW_PASSWORD)
