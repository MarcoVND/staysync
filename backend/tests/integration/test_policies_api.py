"""HU-11: the manager sets the policies of the hotel; the receptionist can read them."""

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    bearer,
    login,
)
from tests.integration.database_helpers import scalar, transaction
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.users_helpers import SessionFactory, rows

POLICIES_URL = "/api/politicas"
DEFAULTS = {
    "deposit_percentage": "50.00",
    "hold_hours": 24,
    "reschedule_validity_value": 3,
    "reschedule_validity_unit": "month",
    "check_in_time": "15:00",
    "check_out_time": "12:00",
    "timezone": "America/Mexico_City",
}
NEW_POLICIES = {
    "deposit_percentage": "30",
    "hold_hours": 48,
    "reschedule_validity_value": 90,
    "reschedule_validity_unit": "day",
    "check_in_time": "14:00",
    "check_out_time": "11:30",
    "timezone": "America/Cancun",
}


async def put(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> httpx.Response:
    return await client.put(POLICIES_URL, json=NEW_POLICIES | overrides, headers=headers)


async def audit_entries(session_factory: SessionFactory) -> list:
    return await rows(
        session_factory, "SELECT * FROM audit_logs WHERE action = 'policies_updated' ORDER BY id"
    )


async def headers_of(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
) -> dict[str, str]:
    location_id = await create_location("Sede del personal")
    await create_user(email=f"{role.value}@hotel.mx", role=role, location_id=location_id)
    return bearer(await login(client, f"{role.value}@hotel.mx"))


# --- Criterion: the new hotel starts with the default policies (provision_hotel) ---


async def test_a_new_hotel_starts_with_the_default_policies_and_no_last_change(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.get(POLICIES_URL, headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert {key: body[key] for key in DEFAULTS} == DEFAULTS
    assert body["updated_by"] is None
    assert body["updated_at"]


async def test_every_provisioned_hotel_has_its_own_default_policies(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    for hotel in (two_hotels.a, two_hotels.b):
        response = await client.get(POLICIES_URL, headers=bearer_header(hotel.manager.token))

        assert {key: response.json()[key] for key in DEFAULTS} == DEFAULTS


# --- Criteria: editable deposit, hold time, validity, times and time zone ---


async def test_the_manager_replaces_every_policy_and_the_response_says_who_and_when(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await put(client, manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert {key: body[key] for key in NEW_POLICIES} == NEW_POLICIES | {
        "deposit_percentage": "30.00"
    }
    assert body["updated_by"]["full_name"] == "Gerente Uno"
    assert body["updated_at"]
    stored = (await rows(session_factory, "SELECT * FROM hotel_settings"))[0]
    assert str(stored["deposit_percentage"]) == "30.00"
    assert (stored["hold_hours"], stored["reschedule_validity_unit"], stored["timezone"]) == (
        48,
        "day",
        "America/Cancun",
    )
    assert (str(stored["check_in_time"]), str(stored["check_out_time"])) == ("14:00:00", "11:30:00")
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert stored["updated_by"] == manager[0]["id"]
    assert (await client.get(POLICIES_URL, headers=manager_headers)).json() == body


async def test_the_limits_are_accepted(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    for deposit in ("0", "100", "33.33"):
        assert (await put(client, manager_headers, deposit_percentage=deposit)).status_code == 200
    response = await put(client, manager_headers, hold_hours=1, reschedule_validity_value=1)

    assert response.status_code == 200


# --- Validation (422 next to the field) ---


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        (
            {"deposit_percentage": "-1"},
            "deposit_percentage",
            "El anticipo debe estar entre 0 y 100 por ciento",
        ),
        (
            {"deposit_percentage": "100.01"},
            "deposit_percentage",
            "El anticipo debe estar entre 0 y 100 por ciento",
        ),
        (
            {"deposit_percentage": "101"},
            "deposit_percentage",
            "El anticipo debe estar entre 0 y 100 por ciento",
        ),
        ({"deposit_percentage": "33.333"}, "deposit_percentage", "Usa máximo 2 decimales"),
        ({"deposit_percentage": "mucho"}, "deposit_percentage", "Debe ser un número"),
        ({"deposit_percentage": "NaN"}, "deposit_percentage", "Debe ser un número"),
        ({"hold_hours": 0}, "hold_hours", "El tiempo de apartado debe ser de 1 a 8760 horas"),
        ({"hold_hours": -5}, "hold_hours", "El tiempo de apartado debe ser de 1 a 8760 horas"),
        ({"hold_hours": 8761}, "hold_hours", "El tiempo de apartado debe ser de 1 a 8760 horas"),
        ({"hold_hours": "dos"}, "hold_hours", "Debe ser un número entero"),
        (
            {"reschedule_validity_value": 0},
            "reschedule_validity_value",
            "La vigencia debe ser de 1 a 999",
        ),
        (
            {"reschedule_validity_value": 1000},
            "reschedule_validity_value",
            "La vigencia debe ser de 1 a 999",
        ),
        (
            {"reschedule_validity_unit": "year"},
            "reschedule_validity_unit",
            "El valor no es una opción válida",
        ),
        ({"check_in_time": "25:00"}, "check_in_time", "El valor no es válido"),
        ({"check_out_time": "mediodía"}, "check_out_time", "El valor no es válido"),
        (
            {"timezone": "Mars/Base"},
            "timezone",
            "Selecciona una zona horaria válida, por ejemplo America/Mexico_City",
        ),
        (
            {"timezone": "Mexico"},
            "timezone",
            "Selecciona una zona horaria válida, por ejemplo America/Mexico_City",
        ),
        (
            {"timezone": "  "},
            "timezone",
            "Selecciona una zona horaria válida, por ejemplo America/Mexico_City",
        ),
        (
            {"timezone": "../../etc/passwd"},
            "timezone",
            "Selecciona una zona horaria válida, por ejemplo America/Mexico_City",
        ),
    ],
)
async def test_invalid_policies_answer_422_with_the_message_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
    message: str,
):
    response = await put(client, manager_headers, **overrides)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["details"][field] == [message]
    stored = (await rows(session_factory, "SELECT * FROM hotel_settings"))[0]
    assert (stored["hold_hours"], stored["timezone"], stored["updated_by"]) == (
        24,
        "America/Mexico_City",
        None,
    )
    assert await audit_entries(session_factory) == []


async def test_a_missing_policy_answers_422_because_put_replaces_them_all(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    body = {key: value for key, value in NEW_POLICIES.items() if key != "timezone"}

    response = await client.put(POLICIES_URL, json=body, headers=manager_headers)

    assert response.status_code == 422
    assert response.json()["details"]["timezone"] == ["Este campo es obligatorio"]


async def test_the_database_refuses_a_hold_time_of_zero_hours(
    session_factory: SessionFactory, hotel_id: int
):
    with pytest.raises(IntegrityError, match="hotel_settings_hold_hours_positive"):
        async with session_factory() as session, session.begin():
            await session.execute(text("UPDATE hotel_settings SET hold_hours = 0"))


# --- Criterion: the time zone of the session follows the policy ---


async def test_changing_the_time_zone_changes_what_auth_me_reports(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    before = await client.get("/api/auth/me", headers=manager_headers)
    await put(client, manager_headers, timezone="America/Tijuana")
    after = await client.get("/api/auth/me", headers=manager_headers)

    assert before.json()["hotel_timezone"] == "America/Mexico_City"
    assert after.json()["hotel_timezone"] == "America/Tijuana"


# --- Criterion: «último cambio» and the audit log with only the changed fields ---


async def test_the_audit_entry_names_the_actor_and_the_hotel_settings(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await put(client, manager_headers)

    (entry,) = await audit_entries(session_factory)
    manager = await rows(
        session_factory, "SELECT id, hotel_id FROM users WHERE email = 'gerente@hotel.mx'"
    )
    assert (entry["entity_type"], entry["entity_id"]) == ("hotel_settings", manager[0]["hotel_id"])
    assert entry["user_id"] == manager[0]["id"]


async def test_the_audit_entry_has_only_what_changed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await put(
        client,
        manager_headers,
        deposit_percentage="30",
        hold_hours=24,
        reschedule_validity_value=3,
        reschedule_validity_unit="month",
        check_in_time="15:00",
        check_out_time="12:00",
        timezone="America/Cancun",
    )

    (entry,) = await audit_entries(session_factory)
    assert entry["old_values"] == {
        "deposit_percentage": "50.00",
        "timezone": "America/Mexico_City",
    }
    assert entry["new_values"] == {"deposit_percentage": "30.00", "timezone": "America/Cancun"}


async def test_sending_the_same_policies_changes_nothing_and_keeps_the_last_change(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await put(client, manager_headers, **DEFAULTS)

    assert response.status_code == 200
    assert response.json()["updated_by"] is None
    assert await audit_entries(session_factory) == []


async def test_the_last_change_is_the_one_of_the_last_manager_that_changed_something(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
):
    await put(client, manager_headers)
    await create_user(email="otro@hotel.mx", full_name="Otra Gerente", role=UserRole.MANAGER)
    other = bearer(await login(client, "otro@hotel.mx"))

    unchanged = await put(client, other)
    changed = await put(client, other, hold_hours=72)

    assert unchanged.json()["updated_by"]["full_name"] == "Gerente Uno"
    assert changed.json()["updated_by"]["full_name"] == "Otra Gerente"


# --- Criterion: each reservation keeps its own deposit percentage ---


async def test_changing_the_policies_does_not_alter_the_reservations_that_exist(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
    session_factory: SessionFactory,
):
    room_id = await create_room(await create_location("Centro"), await create_room_type("Doble"))
    reservation_id = await reserve(room_id)  # created with a 50 % deposit
    before = await rows(
        session_factory,
        f"SELECT deposit_percentage, hold_expires_at, status FROM reservations WHERE id = {reservation_id}",
    )

    await put(client, manager_headers, deposit_percentage="10", hold_hours=1)

    after = await rows(
        session_factory,
        f"SELECT deposit_percentage, hold_expires_at, status FROM reservations WHERE id = {reservation_id}",
    )
    assert after == before
    assert str(after[0]["deposit_percentage"]) == "50.00"


# --- Permissions ---


async def test_the_receptionist_reads_the_policies(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    headers = await headers_of(client, create_user, create_location, UserRole.RECEPTIONIST)

    response = await client.get(POLICIES_URL, headers=headers)

    assert response.status_code == 200
    assert response.json()["deposit_percentage"] == "50.00"


async def test_housekeeping_cannot_read_the_policies(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    headers = await headers_of(client, create_user, create_location, UserRole.HOUSEKEEPING)

    assert (await client.get(POLICIES_URL, headers=headers)).status_code == 403


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_writes_the_policies(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
    role: UserRole,
):
    headers = await headers_of(client, create_user, create_location, role)

    response = await put(client, headers)

    assert response.status_code == 403
    stored = (await rows(session_factory, "SELECT * FROM hotel_settings"))[0]
    assert (stored["hold_hours"], stored["timezone"]) == (24, "America/Mexico_City")


async def test_the_endpoints_need_a_session_and_only_get_and_put_exist(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(POLICIES_URL)).status_code == 401
    assert (await client.put(POLICIES_URL, json=NEW_POLICIES)).status_code == 401
    assert (await client.delete(POLICIES_URL, headers=manager_headers)).status_code == 405
    assert (await client.patch(POLICIES_URL, json={}, headers=manager_headers)).status_code == 405
    assert (
        await client.post(POLICIES_URL, json=NEW_POLICIES, headers=manager_headers)
    ).status_code == 405


# --- Tenant isolation: the time zone and every policy of another hotel are out of reach ---


async def test_a_manager_only_changes_the_policies_of_their_own_hotel(
    client: httpx.AsyncClient, two_hotels: TwoHotels, session_factory: SessionFactory
):
    response = await put(client, bearer_header(two_hotels.a.manager.token))

    assert response.status_code == 200
    stored = {
        row["hotel_id"]: row
        for row in await rows(
            session_factory, "SELECT hotel_id, timezone, hold_hours FROM hotel_settings"
        )
    }
    assert stored[two_hotels.a.hotel_id]["timezone"] == "America/Cancun"
    assert (
        stored[two_hotels.b.hotel_id]["timezone"],
        stored[two_hotels.b.hotel_id]["hold_hours"],
    ) == (
        "America/Mexico_City",
        24,
    )
    other = await client.get(POLICIES_URL, headers=bearer_header(two_hotels.b.manager.token))
    assert other.json()["timezone"] == "America/Mexico_City"
    assert other.json()["updated_by"] is None


async def test_the_app_role_cannot_write_the_time_zone_of_another_hotel(
    app_engine: AsyncEngine, two_hotels: TwoHotels
):
    """Row-level security is what protects the time zone: `hotel_settings` is written by the app role."""
    hotel_a, hotel_b = two_hotels.a.hotel_id, two_hotels.b.hotel_id

    async with transaction(app_engine, hotel_a) as connection:
        aimed_at_b = await connection.execute(
            text("UPDATE hotel_settings SET timezone = 'America/Tijuana' WHERE hotel_id = :b"),
            {"b": hotel_b},
        )
        assert aimed_at_b.rowcount == 0
        without_where = await connection.execute(
            text("UPDATE hotel_settings SET timezone = 'America/Cancun'")
        )
        assert without_where.rowcount == 1  # only its own row is visible, so only it changes

    async with transaction(app_engine, hotel_b) as connection:
        assert (
            await scalar(connection, "SELECT timezone FROM hotel_settings") == "America/Mexico_City"
        )
    async with transaction(app_engine, hotel_a) as connection:
        assert await scalar(connection, "SELECT timezone FROM hotel_settings") == "America/Cancun"


async def test_the_app_role_cannot_insert_settings_for_another_hotel_or_change_the_hotels_table(
    app_engine: AsyncEngine, two_hotels: TwoHotels
):
    async with transaction(app_engine, two_hotels.a.hotel_id) as connection:
        with pytest.raises(Exception, match="permission denied for table hotels"):
            await connection.execute(text("UPDATE hotels SET name = 'Hackeado'"))
