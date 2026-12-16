"""HU-05: the manager deactivates and reactivates users; nothing is deleted."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import text

from backend.domain.users import UserRole
from tests.integration.conftest import (
    PASSWORD,
    CreateHotel,
    CreateLocation,
    CreateUser,
    bearer,
    login,
    login_with_refresh_token,
)
from tests.integration.test_cli import run_create_manager
from tests.integration.users_helpers import (
    USERS_URL,
    SessionFactory,
    create_pending_user,
    rows,
)
from tests.unit.fakes import FakeClock

INVALID_CREDENTIALS = {
    "code": "invalid_credentials",
    "message": "Correo o contraseña incorrectos",
    "details": None,
}


def deactivate_url(user_id: int) -> str:
    return f"{USERS_URL}/{user_id}/desactivar"


def reactivate_url(user_id: int) -> str:
    return f"{USERS_URL}/{user_id}/reactivar"


async def audit_entries(session_factory: SessionFactory, action: str) -> list:
    return await rows(
        session_factory, f"SELECT * FROM audit_logs WHERE action = '{action}' ORDER BY id"
    )


async def attempt_login(client: httpx.AsyncClient, email: str) -> httpx.Response:
    return await client.post("/api/auth/login", json={"email": email, "password": PASSWORD})


# --- Deactivate ---


async def test_deactivating_returns_the_user_inactive_and_stores_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)

    response = await client.post(deactivate_url(user_id), headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert (body["id"], body["is_active"]) == (user_id, False)
    assert body["last_modified_by"]["full_name"] == "Gerente Uno"
    stored = (await rows(session_factory, f"SELECT is_active FROM users WHERE id = {user_id}"))[0]
    assert stored["is_active"] is False
    listed = await client.get(f"{USERS_URL}?status=inactive", headers=manager_headers)
    assert [item["id"] for item in listed.json()["items"]] == [user_id]


async def test_deactivating_closes_every_open_session_and_the_access_token_fails_at_once(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    first, refresh_token = await login_with_refresh_token(client, "bea@hotel.mx")
    second = await login(client, "bea@hotel.mx")
    assert (await client.get("/api/auth/me", headers=bearer(first))).status_code == 200

    await client.post(deactivate_url(user_id), headers=manager_headers)

    open_sessions = await rows(
        session_factory,
        f"SELECT id FROM user_sessions WHERE user_id = {user_id} AND revoked_at IS NULL",
    )
    assert open_sessions == []
    for token in (first, second):
        denied = await client.get("/api/auth/me", headers=bearer(token))
        assert denied.status_code == 401
        assert denied.json()["code"] == "session_expired"
    client.cookies.clear()
    client.cookies.set("staysync_refresh", refresh_token, path="/api/auth")
    refreshed = await client.post("/api/auth/refresh")
    assert refreshed.status_code == 401


async def test_a_deactivated_user_cannot_log_in_and_gets_the_generic_401(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    await client.post(deactivate_url(user_id), headers=manager_headers)
    sessions_before = await rows(session_factory, "SELECT id FROM user_sessions")

    deactivated = await attempt_login(client, "bea@hotel.mx")
    unknown = await attempt_login(client, "nadie@hotel.mx")

    assert deactivated.status_code == 401
    assert deactivated.json() == INVALID_CREDENTIALS
    assert deactivated.text == unknown.text
    assert await rows(session_factory, "SELECT id FROM user_sessions") == sessions_before


async def test_a_deactivated_user_cannot_recover_the_password(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    await client.post(deactivate_url(user_id), headers=manager_headers)
    emails_before = len(await rows(session_factory, "SELECT id FROM email_notifications"))

    inactive = await client.post("/api/auth/password/forgot", json={"email": "bea@hotel.mx"})
    unknown = await client.post("/api/auth/password/forgot", json={"email": "nadie@hotel.mx"})

    assert inactive.status_code == 202
    assert (inactive.status_code, inactive.text) == (unknown.status_code, unknown.text)
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []
    emails = await rows(session_factory, "SELECT id FROM email_notifications")
    assert len(emails) == emails_before


async def test_deactivating_invalidates_the_unused_links_of_the_user(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
):
    pending = await create_pending_user(client, manager_headers)
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL")) == 1

    await client.post(deactivate_url(pending["id"]), headers=manager_headers)

    assert await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL") == []
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens")) == 1


async def test_deactivating_keeps_the_history_of_the_user(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    """Nothing is deleted: the user, their sessions (revoked) and the audit rows that mention them stay."""
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    await login(client, "bea@hotel.mx")
    await client.patch(
        f"{USERS_URL}/{user_id}", json={"full_name": "Beatriz"}, headers=manager_headers
    )
    sessions_before = await rows(
        session_factory, f"SELECT id FROM user_sessions WHERE user_id = {user_id}"
    )
    audit_before = await rows(session_factory, "SELECT id FROM audit_logs")

    await client.post(deactivate_url(user_id), headers=manager_headers)

    users = await rows(session_factory, f"SELECT * FROM users WHERE id = {user_id}")
    assert len(users) == 1
    assert users[0]["full_name"] == "Beatriz"
    sessions = await rows(
        session_factory, f"SELECT id, revoked_at FROM user_sessions WHERE user_id = {user_id}"
    )
    assert [row["id"] for row in sessions] == [row["id"] for row in sessions_before]
    assert all(row["revoked_at"] is not None for row in sessions)
    audit_ids = {row["id"] for row in await rows(session_factory, "SELECT id FROM audit_logs")}
    assert {row["id"] for row in audit_before} <= audit_ids
    about_user = await rows(
        session_factory, f"SELECT action FROM audit_logs WHERE entity_id = {user_id} ORDER BY id"
    )
    assert [row["action"] for row in about_user] == ["user_updated", "user_deactivated"]


async def test_deactivating_is_recorded_in_the_audit_log(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    manager = (await client.get("/api/auth/me", headers=manager_headers)).json()

    await client.post(deactivate_url(user_id), headers=manager_headers)

    entries = await audit_entries(session_factory, "user_deactivated")
    assert len(entries) == 1
    entry = entries[0]
    assert (entry["entity_type"], entry["entity_id"], entry["user_id"]) == (
        "user",
        user_id,
        manager["id"],
    )
    assert entry["old_values"] == {"is_active": True}
    assert entry["new_values"] == {"is_active": False}


async def test_a_manager_cannot_deactivate_their_own_account(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    me = (await client.get("/api/auth/me", headers=manager_headers)).json()

    response = await client.post(deactivate_url(me["id"]), headers=manager_headers)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "cannot_deactivate_self"
    assert body["message"] == "No puedes desactivar tu propia cuenta"
    assert (await client.get("/api/auth/me", headers=manager_headers)).status_code == 200
    stored = (await rows(session_factory, f"SELECT is_active FROM users WHERE id = {me['id']}"))[0]
    assert stored["is_active"] is True
    assert await audit_entries(session_factory, "user_deactivated") == []


async def test_deactivating_an_inactive_user_is_idempotent(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST, is_active=False)

    response = await client.post(deactivate_url(user_id), headers=manager_headers)

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert await audit_entries(session_factory, "user_deactivated") == []


async def test_a_manager_can_deactivate_another_manager(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
):
    other_id = await create_user(email="otro@hotel.mx", role=UserRole.MANAGER, full_name="Otro")

    response = await client.post(deactivate_url(other_id), headers=manager_headers)

    assert response.status_code == 200
    assert (await client.get(USERS_URL, headers=manager_headers)).status_code == 200


async def test_a_hotel_left_without_an_active_manager_can_get_a_new_one(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    """StaySync invites a new manager from the console (HU-41 will add the panel for it)."""
    await create_user(email="unico@hotel.mx", role=UserRole.MANAGER)
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE users SET is_active = false"))

    created = await run_create_manager("Secreta123", email="nuevo@hotel.mx")

    assert created.exit_code == 0, created.output
    response = await client.post(
        "/api/auth/login", json={"email": "nuevo@hotel.mx", "password": "Secreta123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"


# --- Reactivate ---


async def test_reactivating_gives_the_access_back_with_a_new_login(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    old_token = await login(client, "bea@hotel.mx")
    await client.post(deactivate_url(user_id), headers=manager_headers)

    response = await client.post(reactivate_url(user_id), headers=manager_headers)

    assert response.status_code == 200
    assert response.json()["is_active"] is True
    # the sessions closed by the deactivation stay closed; the user logs in again
    assert (await client.get("/api/auth/me", headers=bearer(old_token))).status_code == 401
    assert (await attempt_login(client, "bea@hotel.mx")).status_code == 200
    entries = await audit_entries(session_factory, "user_reactivated")
    assert len(entries) == 1
    assert entries[0]["old_values"] == {"is_active": False}
    assert entries[0]["new_values"] == {"is_active": True}
    assert entries[0]["entity_id"] == user_id


async def test_reactivating_lets_the_user_recover_their_password_again(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    await client.post(deactivate_url(user_id), headers=manager_headers)
    await client.post(reactivate_url(user_id), headers=manager_headers)

    response = await client.post("/api/auth/password/forgot", json={"email": "bea@hotel.mx"})

    assert response.status_code == 202
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL")) == 1


async def test_reactivating_an_active_user_is_idempotent(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)

    response = await client.post(reactivate_url(user_id), headers=manager_headers)

    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert await audit_entries(session_factory, "user_reactivated") == []


async def test_the_last_modification_shows_the_deactivation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    clock: FakeClock,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    clock.advance(timedelta(minutes=1))

    await client.post(deactivate_url(user_id), headers=manager_headers)
    detail = (await client.get(f"{USERS_URL}/{user_id}", headers=manager_headers)).json()

    assert detail["last_modified_by"]["full_name"] == "Gerente Uno"
    assert detail["last_modified_at"] is not None


# --- Scope and permissions ---


async def test_users_of_other_hotels_and_unknown_ids_answer_404(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign_id = await create_user(email="ajeno@otro.mx", hotel=other_hotel_id)

    for user_id in (foreign_id, 999999):
        for url in (deactivate_url(user_id), reactivate_url(user_id)):
            response = await client.post(url, headers=manager_headers)
            assert response.status_code == 404
            assert response.json()["code"] == "not_found"
    stored = (await rows(session_factory, f"SELECT is_active FROM users WHERE id = {foreign_id}"))[
        0
    ]
    assert stored["is_active"] is True


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_can_deactivate_and_reactivate(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
):
    location_id = await create_location()
    user_id = await create_user(
        email="otro@hotel.mx", role=role, location_id=location_id, password=PASSWORD
    )
    headers = bearer(await login(client, "otro@hotel.mx"))

    responses = [
        await client.post(deactivate_url(user_id), headers=headers),
        await client.post(reactivate_url(user_id), headers=headers),
    ]

    assert [response.status_code for response in responses] == [403, 403]


async def test_the_actions_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.post(deactivate_url(1)),
        await client.post(reactivate_url(1)),
    ]

    assert [response.status_code for response in responses] == [401, 401]
