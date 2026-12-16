"""HU-04: the manager edits the name, email, role and location of a user."""

from datetime import timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text

from backend.api import dependencies
from backend.domain.emails import NewEmail
from backend.domain.ports import EmailQueue
from backend.domain.users import UserRole
from tests.integration.conftest import (
    PASSWORD,
    CreateHotel,
    CreateLocation,
    CreateUser,
    bearer,
    login,
)
from tests.integration.users_helpers import (
    USERS_URL,
    SessionFactory,
    create_pending_user,
    raw_token_of,
    rows,
)
from tests.unit.fakes import FakeClock


def user_url(user_id: int) -> str:
    return f"{USERS_URL}/{user_id}"


async def patch(
    client: httpx.AsyncClient, headers: dict[str, str], user_id: int, **body: object
) -> httpx.Response:
    return await client.patch(user_url(user_id), json=body, headers=headers)


async def audit_entries(session_factory: SessionFactory, action: str) -> list:
    return await rows(
        session_factory, f"SELECT * FROM audit_logs WHERE action = '{action}' ORDER BY id"
    )


async def open_sessions(session_factory: SessionFactory, user_id: int) -> int:
    found = await rows(
        session_factory,
        f"SELECT id FROM user_sessions WHERE user_id = {user_id} AND revoked_at IS NULL",
    )
    return len(found)


# --- Detail ---


async def test_the_detail_shows_the_user_and_no_modification_until_someone_edits_them(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_user: CreateUser
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)

    response = await client.get(user_url(user_id), headers=manager_headers)

    assert response.status_code == 200
    assert response.json() | {"last_login_at": None} == {
        "id": user_id,
        "full_name": "Bea",
        "email": "bea@hotel.mx",
        "role": "receptionist",
        "location": None,
        "is_active": True,
        "last_login_at": None,
        "pending_activation": False,
        "last_modified_by": None,
        "last_modified_at": None,
    }


async def test_a_user_created_and_never_edited_has_no_modification(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    user = await create_pending_user(client, manager_headers)

    response = await client.get(user_url(user["id"]), headers=manager_headers)

    assert response.json()["last_modified_by"] is None
    assert response.json()["last_modified_at"] is None


async def test_the_detail_shows_who_and_when_made_the_last_modification(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    clock: FakeClock,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    await patch(client, manager_headers, user_id, full_name="Bea Uno")
    clock.advance(timedelta(minutes=5))
    manager = await client.get("/api/auth/me", headers=manager_headers)

    await patch(client, manager_headers, user_id, full_name="Bea Dos")
    detail = (await client.get(user_url(user_id), headers=manager_headers)).json()

    assert detail["last_modified_by"] == {"id": manager.json()["id"], "full_name": "Gerente Uno"}
    assert detail["last_modified_at"] is not None
    # the PATCH answers the same detail
    again = await patch(client, manager_headers, user_id, full_name="Bea Tres")
    assert again.json()["last_modified_by"]["full_name"] == "Gerente Uno"


async def test_an_unknown_user_and_one_of_another_hotel_answer_404(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign_id = await create_user(email="ajeno@otro.mx", hotel=other_hotel_id)

    for user_id in (foreign_id, 999999):
        assert (await client.get(user_url(user_id), headers=manager_headers)).status_code == 404
        patched = await patch(client, manager_headers, user_id, full_name="Nuevo")
        assert patched.status_code == 404
        assert patched.json()["code"] == "not_found"


# --- Editing the fields ---


async def test_the_name_email_and_role_can_be_edited_and_are_normalized(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)

    response = await patch(
        client,
        manager_headers,
        user_id,
        full_name="  Beatriz Ruiz ",
        email=" Beatriz.Ruiz@Hotel.MX ",
        role="manager",
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["full_name"], body["email"], body["role"]) == (
        "Beatriz Ruiz",
        "beatriz.ruiz@hotel.mx",
        "manager",
    )
    stored = (await rows(session_factory, f"SELECT * FROM users WHERE id = {user_id}"))[0]
    assert (stored["full_name"], stored["email"], stored["role"]) == (
        "Beatriz Ruiz",
        "beatriz.ruiz@hotel.mx",
        "manager",
    )


async def test_a_partial_update_keeps_the_fields_not_sent(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    location_id = await create_location("Centro")
    user_id = await create_user(
        email="rosa@hotel.mx",
        full_name="Rosa",
        role=UserRole.HOUSEKEEPING,
        location_id=location_id,
    )

    response = await patch(client, manager_headers, user_id, full_name="Rosa María")

    body = response.json()
    assert body["full_name"] == "Rosa María"
    assert body["email"] == "rosa@hotel.mx"
    assert body["role"] == "housekeeping"
    assert body["location"] == {"id": location_id, "name": "Centro"}


async def test_the_location_of_housekeeping_can_change(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    centro = await create_location("Centro")
    playa = await create_location("Playa")
    user_id = await create_user(
        email="rosa@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=centro
    )

    response = await patch(client, manager_headers, user_id, location_id=playa)

    assert response.json()["location"] == {"id": playa, "name": "Playa"}


async def test_moving_a_user_to_housekeeping_requires_a_location(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)

    rejected = await patch(client, manager_headers, user_id, role="housekeeping")
    location_id = await create_location("Centro")
    accepted = await patch(
        client, manager_headers, user_id, role="housekeeping", location_id=location_id
    )

    assert rejected.status_code == 422
    assert "location_id" in rejected.json()["details"]
    assert accepted.status_code == 200
    assert accepted.json()["location"] == {"id": location_id, "name": "Centro"}
    assert len(await audit_entries(session_factory, "user_updated")) == 1


async def test_moving_a_user_away_from_housekeeping_clears_the_location(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")
    user_id = await create_user(
        email="rosa@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id
    )

    response = await patch(client, manager_headers, user_id, role="receptionist")

    assert response.status_code == 200
    assert response.json()["location"] is None
    entry = (await audit_entries(session_factory, "user_updated"))[0]
    assert entry["old_values"] == {"role": "housekeeping", "location_id": location_id}
    assert entry["new_values"] == {"role": "receptionist", "location_id": None}


async def test_a_location_for_a_role_that_has_none_is_rejected(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    location_id = await create_location("Centro")
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)

    response = await patch(client, manager_headers, user_id, location_id=location_id)

    assert response.status_code == 422
    assert "location_id" in response.json()["details"]


async def test_a_location_of_another_hotel_or_an_inactive_one_is_rejected(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    centro = await create_location("Centro")
    user_id = await create_user(
        email="rosa@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=centro
    )
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_location("Playa", hotel=other_hotel_id)
    closed = await create_location("Cerrada")
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE locations SET is_active = false WHERE id = :id"), {"id": closed}
        )

    for location_id in (foreign, closed):
        response = await patch(client, manager_headers, user_id, location_id=location_id)
        assert response.status_code == 422
        assert "location_id" in response.json()["details"]


async def test_resending_the_current_closed_location_is_not_an_error(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    """The edit form sends every field; a location closed after the assignment must not block it."""
    location_id = await create_location("Centro")
    user_id = await create_user(
        email="rosa@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id
    )
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE locations SET is_active = false"))

    response = await patch(
        client, manager_headers, user_id, full_name="Rosa Nueva", location_id=location_id
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"full_name": "   "}, "full_name"),
        ({"full_name": "x" * 121}, "full_name"),
        ({"email": "no-es-un-correo"}, "email"),
        ({"email": "a@b"}, "email"),
        ({"role": "owner"}, "role"),
        ({"full_name": ""}, "full_name"),
    ],
)
async def test_the_same_validations_as_the_creation_apply(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)

    response = await patch(client, manager_headers, user_id, **overrides)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["details"]
    stored = (await rows(session_factory, f"SELECT full_name FROM users WHERE id = {user_id}"))[0]
    assert stored["full_name"] == "Bea"


# --- Email ---


async def test_an_email_used_in_the_same_hotel_answers_409_with_the_creation_message(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_user: CreateUser
):
    await create_user(email="luis@hotel.mx", full_name="Luis")
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)

    response = await patch(client, manager_headers, user_id, email="Luis@Hotel.mx")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "email_unavailable"
    assert body["message"] == "Este correo ya está en uso. Usa otro correo."
    assert body["details"] == {"email": [body["message"]]}


async def test_an_email_of_another_hotel_is_refused_without_revealing_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel Secreto Beta", "hotel-secreto")
    await create_user(email="luis@otro.mx", hotel=other_hotel_id)
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)

    response = await patch(client, manager_headers, user_id, email="luis@otro.mx")

    assert response.status_code == 409
    assert response.json()["code"] == "email_unavailable"
    assert "Secreto" not in response.text
    assert await audit_entries(session_factory, "user_updated") == []


async def test_keeping_the_same_email_is_not_a_conflict(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_user: CreateUser
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)

    response = await patch(client, manager_headers, user_id, email=" BEA@hotel.mx ", full_name="B")

    assert response.status_code == 200


async def test_the_database_constraint_guards_the_race_on_the_email_with_the_same_409(
    app: FastAPI,
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
):
    await create_user(email="luis@hotel.mx", full_name="Luis")
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    original = dependencies.get_scoped_user_repository

    def blind_repository(session: dependencies.HotelScopedSession):
        repository = original(session)

        async def nobody(_email: str) -> None:
            return None

        repository.find_hotel_access_by_email = nobody  # type: ignore[method-assign]
        return repository

    app.dependency_overrides[original] = blind_repository

    response = await patch(client, manager_headers, user_id, email="luis@hotel.mx")

    assert response.status_code == 409
    assert response.json()["code"] == "email_unavailable"


async def test_changing_the_email_of_a_user_with_a_password_invalidates_their_unused_links(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    forgot = await client.post("/api/auth/password/forgot", json={"email": "bea@hotel.mx"})
    assert forgot.status_code == 202
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL")) == 1
    clock.advance(timedelta(minutes=5))

    response = await patch(client, manager_headers, user_id, email="beatriz@hotel.mx")

    assert response.status_code == 200
    assert await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL") == []
    emails = await rows(
        session_factory, "SELECT * FROM email_notifications WHERE type = 'account_setup'"
    )
    assert emails == []  # a user with a password gets no new invitation


async def test_changing_the_email_of_a_pending_user_sends_a_new_invitation_to_the_new_address(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    clock: FakeClock,
):
    user = await create_pending_user(client, manager_headers)
    clock.advance(timedelta(minutes=10))

    response = await patch(client, manager_headers, user["id"], email="Nuevo@Hotel.mx")

    assert response.status_code == 200
    tokens = await rows(session_factory, "SELECT * FROM auth_tokens ORDER BY id")
    assert [token["used_at"] is not None for token in tokens] == [True, False]
    assert tokens[1]["expires_at"] == clock.now() + timedelta(hours=72)
    emails = await rows(session_factory, "SELECT * FROM email_notifications ORDER BY id")
    assert [email["recipient_email"] for email in emails] == [
        "luis.perez@hotel.mx",
        "nuevo@hotel.mx",
    ]
    assert emails[1]["type"] == "account_setup"
    assert emails[1]["user_id"] == user["id"]
    assert raw_token_of(emails[0]) != raw_token_of(emails[1])


# --- Role: sessions and own role ---


async def test_changing_the_role_closes_every_session_of_the_user(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    first = await login(client, "bea@hotel.mx")
    second = await login(client, "bea@hotel.mx")
    assert await open_sessions(session_factory, user_id) == 2

    response = await patch(client, manager_headers, user_id, role="manager")

    assert response.status_code == 200
    assert await open_sessions(session_factory, user_id) == 0
    for token in (first, second):
        assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 401
    # they come back with the new permissions
    relogged = bearer(await login(client, "bea@hotel.mx"))
    assert (await client.get(USERS_URL, headers=relogged)).status_code == 200


async def test_editing_without_changing_the_role_keeps_the_sessions_open(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", role=UserRole.RECEPTIONIST)
    token = await login(client, "bea@hotel.mx")

    await patch(client, manager_headers, user_id, full_name="Beatriz", role="receptionist")

    assert await open_sessions(session_factory, user_id) == 1
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200


async def test_a_manager_cannot_change_their_own_role(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    me = (await client.get("/api/auth/me", headers=manager_headers)).json()

    response = await patch(client, manager_headers, me["id"], role="receptionist")

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "cannot_change_own_role"
    assert body["message"] == "No puedes cambiar tu propio rol"
    assert body["details"] == {"role": [body["message"]]}
    assert (await client.get("/api/auth/me", headers=manager_headers)).json()["role"] == "manager"
    assert await audit_entries(session_factory, "user_updated") == []


async def test_a_manager_can_edit_their_own_name_and_resend_their_role(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    me = (await client.get("/api/auth/me", headers=manager_headers)).json()

    response = await patch(
        client, manager_headers, me["id"], full_name="Gerente Nuevo", role="manager"
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Gerente Nuevo"


# --- Audit ---


async def test_the_audit_entry_stores_only_the_fields_that_changed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)
    manager = (await client.get("/api/auth/me", headers=manager_headers)).json()

    await patch(
        client, manager_headers, user_id, full_name="Beatriz", email="bea@hotel.mx", role="manager"
    )

    entries = await audit_entries(session_factory, "user_updated")
    assert len(entries) == 1
    entry = entries[0]
    assert entry["entity_type"] == "user"
    assert entry["entity_id"] == user_id
    assert entry["user_id"] == manager["id"]
    assert entry["old_values"] == {"full_name": "Bea", "role": "receptionist"}
    assert entry["new_values"] == {"full_name": "Beatriz", "role": "manager"}


async def test_an_email_change_is_audited_without_any_token(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    user = await create_pending_user(client, manager_headers)

    await patch(client, manager_headers, user["id"], email="nuevo@hotel.mx")

    entry = (await audit_entries(session_factory, "user_updated"))[0]
    assert entry["old_values"] == {"email": "luis.perez@hotel.mx"}
    assert entry["new_values"] == {"email": "nuevo@hotel.mx"}
    assert "token" not in str(entry).lower().replace("auth_token", "")


async def test_an_update_that_changes_nothing_is_a_no_op(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    user_id = await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)
    token = await login(client, "bea@hotel.mx")

    response = await patch(
        client,
        manager_headers,
        user_id,
        full_name=" Bea ",
        email="BEA@hotel.mx",
        role="receptionist",
        location_id=None,
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Bea"
    assert response.json()["last_modified_at"] is None
    assert await audit_entries(session_factory, "user_updated") == []
    assert await open_sessions(session_factory, user_id) == 1
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200


# --- One transaction ---


class FailingEmailQueue(EmailQueue):
    async def enqueue(self, email: NewEmail) -> int:
        raise RuntimeError("the queue is down")


async def test_a_failure_rolls_back_the_whole_update(
    app: FastAPI,
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
):
    user = await create_pending_user(client, manager_headers)
    app.dependency_overrides[dependencies.get_email_queue] = lambda: FailingEmailQueue()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as failing_client:
        response = await failing_client.patch(
            user_url(user["id"]),
            json={"email": "nuevo@hotel.mx", "role": "manager"},
            headers=manager_headers,
        )

    assert response.status_code == 500
    stored = (await rows(session_factory, f"SELECT * FROM users WHERE id = {user['id']}"))[0]
    assert (stored["email"], stored["role"]) == ("luis.perez@hotel.mx", "receptionist")
    assert await audit_entries(session_factory, "user_updated") == []
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens WHERE used_at IS NULL")) == 1


# --- Permissions ---


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_reaches_the_detail_and_the_edit(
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
        await client.get(user_url(user_id), headers=headers),
        await client.patch(user_url(user_id), json={"full_name": "X"}, headers=headers),
    ]

    assert [response.status_code for response in responses] == [403, 403]


async def test_the_detail_and_the_edit_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.get(user_url(1)),
        await client.patch(user_url(1), json={"full_name": "X"}),
    ]

    assert [response.status_code for response in responses] == [401, 401]
