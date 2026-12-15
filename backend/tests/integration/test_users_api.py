"""HU-03: the manager creates hotel users, who receive a link by email to define their password."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.domain.emails import NewEmail
from backend.domain.ports import EmailQueue, UserRepository
from backend.domain.users import UserRole
from backend.infrastructure.security import Sha256TokenHasher
from tests.integration.conftest import (
    PASSWORD,
    CreateHotel,
    CreateLocation,
    CreateUser,
    bearer,
    login,
)
from tests.unit.fakes import FakeClock

SessionFactory = async_sessionmaker[AsyncSession]
USERS_URL = "/api/usuarios"
PUBLIC_APP_URL = "https://app.staysync.test"


@pytest.fixture
async def manager_headers(create_user: CreateUser, client: httpx.AsyncClient) -> dict[str, str]:
    await create_user(email="gerente@hotel.mx", role=UserRole.MANAGER, full_name="Gerente Uno")
    return bearer(await login(client, "gerente@hotel.mx"))


def new_user_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "full_name": "  Luis Pérez ",
        "email": " Luis.Perez@Hotel.MX ",
        "role": "receptionist",
    }
    return body | overrides


async def rows(session_factory: SessionFactory, query: str) -> list:
    async with session_factory() as session:
        return list((await session.execute(text(query))).mappings())


async def create_pending_user(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> dict:
    response = await client.post(USERS_URL, json=new_user_body(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def raw_token_of(email_row: dict) -> str:
    link = email_row["template_data"]["setup_link"]
    return parse_qs(urlparse(link).query)["token"][0]


# --- Creation ---


async def test_creating_a_user_returns_201_without_password_and_normalizes_the_email(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await client.post(USERS_URL, json=new_user_body(), headers=manager_headers)

    assert response.status_code == 201
    body = response.json()
    assert body | {"id": 0} == {
        "id": 0,
        "full_name": "Luis Pérez",
        "email": "luis.perez@hotel.mx",
        "role": "receptionist",
        "location": None,
        "is_active": True,
        "last_login_at": None,
        "pending_activation": True,
    }
    stored = (
        await rows(session_factory, "SELECT * FROM users WHERE email = 'luis.perez@hotel.mx'")
    )[0]
    assert stored["password_hash"] is None
    assert stored["is_active"] is True


async def test_creating_a_user_stores_a_hashed_setup_token_that_lasts_72_hours(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    clock: FakeClock,
):
    user = await create_pending_user(client, manager_headers)

    token = (await rows(session_factory, "SELECT * FROM auth_tokens"))[0]
    email = (await rows(session_factory, "SELECT * FROM email_notifications"))[0]
    raw_token = raw_token_of(email)
    assert token["user_id"] == user["id"]
    assert token["purpose"] == "account_setup"
    assert token["used_at"] is None
    assert token["expires_at"] == clock.now() + timedelta(hours=72)
    assert token["token_hash"] == Sha256TokenHasher().hash(raw_token)
    assert raw_token not in token["token_hash"]
    assert len(raw_token) >= 40


async def test_creating_a_user_queues_the_account_setup_email_with_the_link(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    user = await create_pending_user(client, manager_headers)

    emails = await rows(session_factory, "SELECT * FROM email_notifications")
    assert len(emails) == 1
    email = emails[0]
    assert email["type"] == "account_setup"
    assert email["status"] == "queued"
    assert email["recipient_email"] == "luis.perez@hotel.mx"
    assert email["user_id"] == user["id"]
    data = email["template_data"]
    assert data["full_name"] == "Luis Pérez"
    assert data["role_name"] == "Recepcionista"
    assert data["expires_in_hours"] == 72
    assert data["setup_link"].startswith(f"{PUBLIC_APP_URL}/activar-cuenta?token=")


async def test_creating_a_user_is_recorded_in_the_audit_log_without_the_token(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    create_user: CreateUser,
):
    user = await create_pending_user(client, manager_headers)

    entries = await rows(session_factory, "SELECT * FROM audit_logs WHERE entity_type = 'user'")
    assert len(entries) == 1
    entry = entries[0]
    assert entry["action"] == "user_created"
    assert entry["entity_id"] == user["id"]
    manager = (await rows(session_factory, "SELECT id FROM users WHERE role = 'manager'"))[0]
    assert entry["user_id"] == manager["id"]
    assert entry["new_values"] == {
        "full_name": "Luis Pérez",
        "email": "luis.perez@hotel.mx",
        "role": "receptionist",
        "location_id": None,
        "is_active": True,
    }
    email = (await rows(session_factory, "SELECT * FROM email_notifications"))[0]
    assert raw_token_of(email) not in str(entry["new_values"])


async def test_housekeeping_needs_an_active_location_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
):
    location_id = await create_location("Centro")

    created = await create_pending_user(
        client, manager_headers, role="housekeeping", location_id=location_id
    )

    assert created["location"] == {"id": location_id, "name": "Centro"}


async def test_housekeeping_without_a_location_is_rejected_with_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.post(
        USERS_URL, json=new_user_body(role="housekeeping"), headers=manager_headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert "location_id" in response.json()["details"]


async def test_a_location_for_another_role_is_rejected_with_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
):
    location_id = await create_location()

    response = await client.post(
        USERS_URL, json=new_user_body(location_id=location_id), headers=manager_headers
    )

    assert response.status_code == 422
    assert "location_id" in response.json()["details"]


async def test_an_inactive_location_is_rejected_with_422(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    location_id = await create_location()
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE locations SET is_active = false"))

    response = await client.post(
        USERS_URL,
        json=new_user_body(role="housekeeping", location_id=location_id),
        headers=manager_headers,
    )

    assert response.status_code == 422
    assert "location_id" in response.json()["details"]


async def test_a_location_of_another_hotel_is_rejected_with_422(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign_location_id = await create_location("Playa", hotel=other_hotel_id)

    response = await client.post(
        USERS_URL,
        json=new_user_body(role="housekeeping", location_id=foreign_location_id),
        headers=manager_headers,
    )

    assert response.status_code == 422
    assert "location_id" in response.json()["details"]
    assert await rows(session_factory, "SELECT * FROM users WHERE role = 'housekeeping'") == []


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"full_name": "   "}, "full_name"),
        ({"full_name": "x" * 121}, "full_name"),
        ({"email": "no-es-un-correo"}, "email"),
        ({"email": "a@b"}, "email"),
        ({"email": ""}, "email"),
    ],
)
async def test_name_and_email_must_be_valid(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
):
    response = await client.post(
        USERS_URL, json=new_user_body(**overrides), headers=manager_headers
    )

    assert response.status_code == 422
    assert field in response.json()["details"]
    assert len(await rows(session_factory, "SELECT * FROM users")) == 1  # only the manager


@pytest.mark.parametrize("missing", ["full_name", "email", "role"])
async def test_every_field_is_required(
    client: httpx.AsyncClient, manager_headers: dict[str, str], missing: str
):
    body = new_user_body()
    del body[missing]

    response = await client.post(USERS_URL, json=body, headers=manager_headers)

    assert response.status_code == 422
    assert response.json()["details"][missing] == ["Este campo es obligatorio"]


async def test_an_unknown_role_is_rejected(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.post(
        USERS_URL, json=new_user_body(role="owner"), headers=manager_headers
    )

    assert response.status_code == 422
    assert "role" in response.json()["details"]


# --- Email uniqueness across hotels ---


async def test_an_email_used_in_the_same_hotel_answers_409_email_unavailable(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_user: CreateUser
):
    await create_user(email="luis.perez@hotel.mx", full_name="Luis Existente")

    response = await client.post(USERS_URL, json=new_user_body(), headers=manager_headers)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "email_unavailable"
    assert body["details"] == {"email": [body["message"]]}


async def test_an_email_used_in_another_hotel_is_refused_without_revealing_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel Secreto Beta", "hotel-secreto")
    await create_user(email="luis.perez@hotel.mx", hotel=other_hotel_id)

    response = await client.post(USERS_URL, json=new_user_body(), headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "email_unavailable"
    assert "Secreto" not in response.text
    assert "Beta" not in response.text
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []
    assert await rows(session_factory, "SELECT * FROM email_notifications") == []


async def test_the_database_constraint_guards_the_race_with_the_same_409(
    app: FastAPI,
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    """The lookup finds nothing (another request has not committed yet): the unique index decides."""
    await create_user(email="luis.perez@hotel.mx")
    original = dependencies.get_scoped_user_repository

    def blind_repository(session: dependencies.HotelScopedSession) -> UserRepository:
        repository = original(session)

        async def nobody(_email: str) -> None:
            return None

        repository.find_hotel_access_by_email = nobody  # type: ignore[method-assign]
        return repository

    app.dependency_overrides[original] = blind_repository

    response = await client.post(USERS_URL, json=new_user_body(), headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "email_unavailable"
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []


# --- One transaction ---


class FailingEmailQueue(EmailQueue):
    async def enqueue(self, email: NewEmail) -> int:
        raise RuntimeError("the queue is down")


async def test_a_failure_rolls_back_the_user_the_token_the_email_and_the_audit_entry(
    app: FastAPI, manager_headers: dict[str, str], session_factory: SessionFactory
):
    app.dependency_overrides[dependencies.get_email_queue] = lambda: FailingEmailQueue()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as failing_client:
        response = await failing_client.post(
            USERS_URL, json=new_user_body(), headers=manager_headers
        )

    assert response.status_code == 500
    assert await rows(session_factory, "SELECT * FROM users WHERE role = 'receptionist'") == []
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []
    assert await rows(session_factory, "SELECT * FROM email_notifications") == []
    assert (
        await rows(session_factory, "SELECT * FROM audit_logs WHERE action = 'user_created'") == []
    )


# --- Permissions ---


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_reaches_the_user_endpoints(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
):
    location_id = await create_location()
    created_id = await create_user(
        email="otro@hotel.mx", role=role, location_id=location_id, password=PASSWORD
    )
    headers = bearer(await login(client, "otro@hotel.mx"))

    responses = [
        await client.get(USERS_URL, headers=headers),
        await client.post(USERS_URL, json=new_user_body(), headers=headers),
        await client.post(f"{USERS_URL}/{created_id}/reenviar-invitacion", headers=headers),
        await client.get("/api/locaciones", headers=headers),
    ]

    assert [response.status_code for response in responses] == [403] * 4


async def test_the_endpoints_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.get(USERS_URL),
        await client.post(USERS_URL, json=new_user_body()),
        await client.post(f"{USERS_URL}/1/reenviar-invitacion"),
        await client.get("/api/locaciones"),
    ]

    assert [response.status_code for response in responses] == [401] * 4


# --- List ---


async def test_the_list_shows_the_columns_of_every_user_with_stable_pagination(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    location_id = await create_location("Centro")
    await create_user(
        email="rosa@hotel.mx",
        role=UserRole.HOUSEKEEPING,
        full_name="Rosa Limpia",
        location_id=location_id,
    )
    await create_user(email="bea@hotel.mx", full_name="bea Recepción", role=UserRole.RECEPTIONIST)
    await create_user(email="pendiente@hotel.mx", full_name="Zoe Pendiente", password=None)

    response = await client.get(USERS_URL, headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 4
    assert body["page"] == 1
    assert [item["full_name"] for item in body["items"]] == [
        "bea Recepción",
        "Gerente Uno",
        "Rosa Limpia",
        "Zoe Pendiente",
    ]
    rosa = body["items"][2]
    assert rosa["location"] == {"id": location_id, "name": "Centro"}
    assert rosa["role"] == "housekeeping"
    assert body["items"][1]["location"] is None
    assert body["items"][1]["last_login_at"] is not None  # the manager logged in to call the API
    assert [item["pending_activation"] for item in body["items"]] == [False, False, False, True]

    first_page = await client.get(f"{USERS_URL}?page=1&page_size=3", headers=manager_headers)
    second_page = await client.get(f"{USERS_URL}?page=2&page_size=3", headers=manager_headers)
    assert [item["full_name"] for item in first_page.json()["items"]] == [
        "bea Recepción",
        "Gerente Uno",
        "Rosa Limpia",
    ]
    assert [item["full_name"] for item in second_page.json()["items"]] == ["Zoe Pendiente"]
    assert second_page.json()["total"] == 4


async def test_the_list_filters_by_role_and_by_status(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_user: CreateUser
):
    await create_user(email="bea@hotel.mx", full_name="Bea", role=UserRole.RECEPTIONIST)
    await create_user(
        email="inactiva@hotel.mx", full_name="Inactiva", role=UserRole.RECEPTIONIST, is_active=False
    )
    await create_user(
        email="pendiente@hotel.mx", full_name="Pendiente", role=UserRole.RECEPTIONIST, password=None
    )

    async def names(query: str) -> list[str]:
        response = await client.get(f"{USERS_URL}?{query}", headers=manager_headers)
        assert response.status_code == 200
        return [item["full_name"] for item in response.json()["items"]]

    assert await names("role=manager") == ["Gerente Uno"]
    assert await names("role=receptionist") == ["Bea", "Inactiva", "Pendiente"]
    assert await names("status=active") == ["Bea", "Gerente Uno"]
    assert await names("status=inactive") == ["Inactiva"]
    assert await names("status=pending") == ["Pendiente"]
    assert await names("role=receptionist&status=pending") == ["Pendiente"]


async def test_the_list_rejects_invalid_filters_and_page_sizes(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    for query in ("role=owner", "status=gone", "page=0", "page_size=0", "page_size=101"):
        response = await client.get(f"{USERS_URL}?{query}", headers=manager_headers)
        assert response.status_code == 422, query


async def test_the_list_only_shows_the_users_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    await create_user(email="ajeno@otro.mx", full_name="Ajeno", hotel=other_hotel_id)

    response = await client.get(USERS_URL, headers=manager_headers)

    assert [item["full_name"] for item in response.json()["items"]] == ["Gerente Uno"]
    assert response.json()["total"] == 1


# --- Locations ---


async def test_the_locations_endpoint_lists_the_active_locations_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    playa = await create_location("Playa")
    centro = await create_location("Centro")
    closed = await create_location("Cerrada")
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    await create_location("De otro hotel", hotel=other_hotel_id)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE locations SET is_active = false WHERE id = :id"), {"id": closed}
        )

    response = await client.get("/api/locaciones", headers=manager_headers)

    assert response.status_code == 200
    assert response.json() == [
        {"id": centro, "name": "Centro"},
        {"id": playa, "name": "Playa"},
    ]


# --- Resend ---


async def test_resending_invalidates_the_previous_token_and_issues_a_new_one(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    clock: FakeClock,
):
    user = await create_pending_user(client, manager_headers)
    clock.advance(timedelta(minutes=10))

    response = await client.post(
        f"{USERS_URL}/{user['id']}/reenviar-invitacion", headers=manager_headers
    )

    assert response.status_code == 202
    tokens = await rows(session_factory, "SELECT * FROM auth_tokens ORDER BY id")
    assert len(tokens) == 2
    assert tokens[0]["used_at"] == clock.now()
    assert tokens[1]["used_at"] is None
    assert tokens[1]["expires_at"] == clock.now() + timedelta(hours=72)
    emails = await rows(session_factory, "SELECT * FROM email_notifications ORDER BY id")
    assert [email["type"] for email in emails] == ["account_setup", "account_setup"]
    assert raw_token_of(emails[0]) != raw_token_of(emails[1])
    assert tokens[1]["token_hash"] == Sha256TokenHasher().hash(raw_token_of(emails[1]))


async def test_resending_is_recorded_in_the_audit_log(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    user = await create_pending_user(client, manager_headers)

    await client.post(f"{USERS_URL}/{user['id']}/reenviar-invitacion", headers=manager_headers)

    actions = [
        row["action"]
        for row in await rows(session_factory, "SELECT action FROM audit_logs ORDER BY id")
    ]
    assert actions == ["user_created", "invitation_resent"]


async def test_resending_to_a_user_with_a_password_answers_409(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    active_id = await create_user(email="activa@hotel.mx")

    response = await client.post(
        f"{USERS_URL}/{active_id}/reenviar-invitacion", headers=manager_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "user_already_active"
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []
    assert await rows(session_factory, "SELECT * FROM email_notifications") == []


async def test_resending_to_a_user_of_another_hotel_answers_404(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_user: CreateUser,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign_id = await create_user(email="ajeno@otro.mx", password=None, hotel=other_hotel_id)

    response = await client.post(
        f"{USERS_URL}/{foreign_id}/reenviar-invitacion", headers=manager_headers
    )

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_resending_to_an_unknown_user_answers_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.post(f"{USERS_URL}/9999/reenviar-invitacion", headers=manager_headers)

    assert response.status_code == 404
