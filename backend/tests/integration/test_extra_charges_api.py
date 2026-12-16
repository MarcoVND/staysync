"""HU-11: the manager keeps the catalog of extra charges; the receptionist can read it."""

import asyncio

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateHotel,
    CreateLocation,
    CreateUser,
    bearer,
    login,
)
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.users_helpers import SessionFactory, rows

EXTRA_CHARGES_URL = "/api/cargos-extra"
INITIAL_NAMES = ["Daños", "Mascota", "Persona adicional", "Salida tardía"]


def charge_url(charge_id: int) -> str:
    return f"{EXTRA_CHARGES_URL}/{charge_id}"


async def create(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> httpx.Response:
    body = {"name": "Desayuno", "suggested_amount": "80"} | overrides
    return await client.post(EXTRA_CHARGES_URL, json=body, headers=headers)


async def audit_entries(session_factory: SessionFactory, action: str) -> list:
    return await rows(
        session_factory, f"SELECT * FROM audit_logs WHERE action = '{action}' ORDER BY id"
    )


async def charge_named(client: httpx.AsyncClient, headers: dict[str, str], name: str) -> dict:
    listed = (await client.get(EXTRA_CHARGES_URL, headers=headers)).json()
    return next(charge for charge in listed if charge["name"] == name)


async def headers_of(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
) -> dict[str, str]:
    location_id = await create_location("Sede del personal")
    await create_user(email=f"{role.value}@hotel.mx", role=role, location_id=location_id)
    return bearer(await login(client, f"{role.value}@hotel.mx"))


# --- Criterion: a new hotel starts with the four initial charges (provision_hotel) ---


async def test_a_new_hotel_starts_with_the_four_system_charges(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await client.get(EXTRA_CHARGES_URL, headers=manager_headers)

    assert response.status_code == 200
    listed = response.json()
    assert [charge["name"] for charge in listed] == INITIAL_NAMES
    assert all(
        charge["is_system"] and charge["is_active"] and charge["suggested_amount"] == "0.00"
        for charge in listed
    )
    codes = await rows(session_factory, "SELECT name, system_code FROM extra_charge_types")
    assert {row["name"]: row["system_code"] for row in codes} == {
        "Persona adicional": "additional_person",
        "Salida tardía": "late_checkout",
        "Mascota": "pet",
        "Daños": "damages",
    }


async def test_every_provisioned_hotel_gets_its_own_initial_catalog(
    client: httpx.AsyncClient, two_hotels: TwoHotels, session_factory: SessionFactory
):
    for hotel in (two_hotels.a, two_hotels.b):
        response = await client.get(EXTRA_CHARGES_URL, headers=bearer_header(hotel.manager.token))

        assert [charge["name"] for charge in response.json()] == INITIAL_NAMES
    total = await rows(session_factory, "SELECT count(*) AS total FROM extra_charge_types")
    assert total[0]["total"] == 8


# --- Criterion: a catalog with a suggested amount ---


async def test_the_manager_adds_a_charge_that_is_not_of_the_system(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await create(client, manager_headers, name="  Desayuno ", suggested_amount="80.5")

    assert response.status_code == 201
    assert response.json() == {
        "id": response.json()["id"],
        "name": "Desayuno",
        "suggested_amount": "80.50",
        "is_system": False,
        "is_active": True,
    }
    stored = await rows(
        session_factory,
        f"SELECT system_code FROM extra_charge_types WHERE id = {response.json()['id']}",
    )
    assert stored[0]["system_code"] is None


async def test_the_amount_defaults_to_free_and_travels_as_a_decimal_string(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.post(
        EXTRA_CHARGES_URL, json={"name": "Cortesía"}, headers=manager_headers
    )

    assert response.status_code == 201
    assert response.json()["suggested_amount"] == "0.00"
    assert isinstance(response.json()["suggested_amount"], str)


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        ({"name": "   "}, "name", "Escribe el nombre del cargo"),
        ({"name": "x" * 81}, "name", "El nombre no puede tener más de 80 caracteres"),
        ({"suggested_amount": "-1"}, "suggested_amount", "El monto sugerido no puede ser negativo"),
        ({"suggested_amount": "1.999"}, "suggested_amount", "Usa máximo 2 decimales"),
        ({"suggested_amount": "mucho"}, "suggested_amount", "Debe ser un número"),
        ({"suggested_amount": "1000000000"}, "suggested_amount", "El monto es demasiado grande"),
    ],
)
async def test_invalid_fields_answer_422_with_the_message_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
    message: str,
):
    response = await create(client, manager_headers, **overrides)

    assert response.status_code == 422
    assert response.json()["details"][field] == [message]
    assert len(await rows(session_factory, "SELECT id FROM extra_charge_types")) == 4
    assert await audit_entries(session_factory, "extra_charge_created") == []


async def test_a_free_charge_is_valid(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    assert (await create(client, manager_headers, suggested_amount="0")).status_code == 201


# --- Criterion: the names are not repeated within the hotel ---


@pytest.mark.parametrize("duplicate", ["Mascota", "mascota", "  SALIDA TARDÍA  "])
async def test_a_repeated_name_answers_409_next_to_the_name_field_ignoring_case(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    duplicate: str,
):
    response = await create(client, manager_headers, name=duplicate)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "extra_charge_name_unavailable"
    assert body["details"] == {"name": ["Ya existe un cargo extra con ese nombre"]}
    assert len(await rows(session_factory, "SELECT id FROM extra_charge_types")) == 4


async def test_editing_to_the_name_of_another_charge_answers_409_but_keeping_its_own_is_fine(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    breakfast = (await create(client, manager_headers)).json()["id"]

    taken = await client.patch(
        charge_url(breakfast), json={"name": "MASCOTA"}, headers=manager_headers
    )
    own = await client.patch(
        charge_url(breakfast), json={"name": "desayuno"}, headers=manager_headers
    )

    assert taken.status_code == 409
    assert taken.json()["details"] == {"name": ["Ya existe un cargo extra con ese nombre"]}
    assert own.status_code == 200


async def test_two_simultaneous_requests_with_the_same_name_cannot_both_win(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    results = await asyncio.gather(
        *(create(client, manager_headers, name=name) for name in ("Spa", "SPA", "spa"))
    )

    assert sorted(response.status_code for response in results) == [201, 409, 409]
    assert len(await rows(session_factory, "SELECT id FROM extra_charge_types")) == 5


async def test_the_database_itself_refuses_a_name_that_differs_only_by_case(
    session_factory: SessionFactory, hotel_id: int
):
    with pytest.raises(IntegrityError, match="extra_charge_types_name_lower_uq"):
        async with session_factory() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO extra_charge_types (hotel_id, name, suggested_amount) "
                    "VALUES (:hotel_id, 'MASCOTA', 1)"
                ),
                {"hotel_id": hotel_id},
            )


async def test_another_hotel_may_use_the_same_name(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_hotel: CreateHotel
):
    await create_hotel("Hotel B", "hotel-b")  # it has its own «Mascota»

    assert (await create(client, manager_headers, name="Desayuno")).status_code == 201
    listed = (await client.get(EXTRA_CHARGES_URL, headers=manager_headers)).json()
    assert len([charge for charge in listed if charge["name"] == "Mascota"]) == 1


# --- Criterion: the system charges are marked and cannot be deactivated ---


async def test_the_list_marks_the_system_charges_and_not_the_ones_of_the_hotel(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create(client, manager_headers)

    listed = (await client.get(EXTRA_CHARGES_URL, headers=manager_headers)).json()

    assert {charge["name"]: charge["is_system"] for charge in listed} == {
        "Daños": True,
        "Desayuno": False,
        "Mascota": True,
        "Persona adicional": True,
        "Salida tardía": True,
    }


async def test_a_system_charge_cannot_be_deactivated_409(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    late = await charge_named(client, manager_headers, "Salida tardía")

    response = await client.patch(
        charge_url(late["id"]), json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "extra_charge_is_system"
    assert body["message"] == "Los cargos del sistema no se pueden desactivar"
    stored = await rows(
        session_factory, f"SELECT is_active FROM extra_charge_types WHERE id = {late['id']}"
    )
    assert stored[0]["is_active"] is True
    assert await audit_entries(session_factory, "extra_charge_deactivated") == []


async def test_a_system_charge_can_be_renamed_and_repriced_and_keeps_its_code(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    late = await charge_named(client, manager_headers, "Salida tardía")

    response = await client.patch(
        charge_url(late["id"]),
        json={"name": "Check-out tardío", "suggested_amount": "250"},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert response.json() | {"id": late["id"]} == {
        "id": late["id"],
        "name": "Check-out tardío",
        "suggested_amount": "250.00",
        "is_system": True,
        "is_active": True,
    }
    stored = await rows(
        session_factory, f"SELECT system_code FROM extra_charge_types WHERE id = {late['id']}"
    )
    assert stored[0]["system_code"] == "late_checkout"


async def test_the_system_code_cannot_be_changed_through_the_api(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    pet = await charge_named(client, manager_headers, "Mascota")

    await client.patch(
        charge_url(pet["id"]),
        json={"system_code": "hacked", "is_system": False},
        headers=manager_headers,
    )

    stored = await rows(
        session_factory, f"SELECT system_code FROM extra_charge_types WHERE id = {pet['id']}"
    )
    assert stored[0]["system_code"] == "pet"


async def test_a_charge_of_the_hotel_is_deactivated_and_reactivated_and_audited(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    breakfast = (await create(client, manager_headers)).json()["id"]

    off = await client.patch(
        charge_url(breakfast), json={"is_active": False}, headers=manager_headers
    )
    hidden = (await client.get(EXTRA_CHARGES_URL, headers=manager_headers)).json()
    shown = (
        await client.get(
            EXTRA_CHARGES_URL, params={"include_inactive": "true"}, headers=manager_headers
        )
    ).json()
    on = await client.patch(
        charge_url(breakfast), json={"is_active": True}, headers=manager_headers
    )

    assert (off.status_code, off.json()["is_active"]) == (200, False)
    assert "Desayuno" not in [charge["name"] for charge in hidden]
    assert "Desayuno" in [charge["name"] for charge in shown]
    assert on.json()["is_active"] is True
    (deactivated,) = await audit_entries(session_factory, "extra_charge_deactivated")
    (reactivated,) = await audit_entries(session_factory, "extra_charge_reactivated")
    assert deactivated["new_values"] == {"is_active": False}
    assert reactivated["new_values"] == {"is_active": True}


# --- Editing and audit ---


async def test_a_partial_edit_changes_only_what_is_sent_and_audits_only_that(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    breakfast = (await create(client, manager_headers)).json()["id"]

    response = await client.patch(
        charge_url(breakfast),
        json={"suggested_amount": "95", "name": None},
        headers=manager_headers,
    )

    assert (response.json()["name"], response.json()["suggested_amount"]) == ("Desayuno", "95.00")
    (entry,) = await audit_entries(session_factory, "extra_charge_updated")
    assert (entry["old_values"], entry["new_values"]) == (
        {"suggested_amount": "80.00"},
        {"suggested_amount": "95.00"},
    )


async def test_an_edit_without_real_changes_writes_nothing(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    breakfast = (await create(client, manager_headers)).json()["id"]

    response = await client.patch(
        charge_url(breakfast),
        json={"name": " Desayuno ", "suggested_amount": "80.00"},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert await audit_entries(session_factory, "extra_charge_updated") == []


async def test_the_creation_is_audited_with_the_actor_and_the_new_values(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    created = (await create(client, manager_headers)).json()

    (entry,) = await audit_entries(session_factory, "extra_charge_created")
    assert entry["entity_id"] == created["id"]
    assert entry["old_values"] is None
    assert entry["new_values"] == {
        "name": "Desayuno",
        "suggested_amount": "80.00",
        "is_active": True,
    }
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert entry["user_id"] == manager[0]["id"]


async def test_a_refused_request_leaves_no_audit_entry(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await create(client, manager_headers)
    await create(client, manager_headers)

    assert len(await audit_entries(session_factory, "extra_charge_created")) == 1


# --- Permissions ---


async def test_the_receptionist_reads_the_active_charges_only(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
):
    breakfast = (await create(client, manager_headers)).json()["id"]
    await client.patch(charge_url(breakfast), json={"is_active": False}, headers=manager_headers)
    headers = await headers_of(client, create_user, create_location, UserRole.RECEPTIONIST)

    response = await client.get(EXTRA_CHARGES_URL, headers=headers)
    with_inactive = await client.get(
        EXTRA_CHARGES_URL, params={"include_inactive": "true"}, headers=headers
    )

    assert [charge["name"] for charge in response.json()] == INITIAL_NAMES
    assert with_inactive.status_code == 403


async def test_housekeeping_cannot_read_the_catalog(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    headers = await headers_of(client, create_user, create_location, UserRole.HOUSEKEEPING)

    assert (await client.get(EXTRA_CHARGES_URL, headers=headers)).status_code == 403


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_writes_the_catalog(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
    role: UserRole,
):
    existing = (await create(client, manager_headers)).json()["id"]
    headers = await headers_of(client, create_user, create_location, role)

    responses = [
        await create(client, headers, name="Otro"),
        await client.patch(charge_url(existing), json={"name": "Hackeado"}, headers=headers),
        await client.patch(charge_url(existing), json={"is_active": False}, headers=headers),
    ]

    assert [response.status_code for response in responses] == [403] * 3
    stored = await rows(
        session_factory, f"SELECT name, is_active FROM extra_charge_types WHERE id = {existing}"
    )
    assert (stored[0]["name"], stored[0]["is_active"]) == ("Desayuno", True)


async def test_the_endpoints_need_a_session_and_there_is_no_delete(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    existing = (await create(client, manager_headers)).json()["id"]

    assert (await client.get(EXTRA_CHARGES_URL)).status_code == 401
    assert (await client.post(EXTRA_CHARGES_URL, json={"name": "X"})).status_code == 401
    assert (await client.patch(charge_url(existing), json={"name": "X"})).status_code == 401
    assert (await client.delete(charge_url(existing), headers=manager_headers)).status_code == 405


# --- Tenant isolation ---


async def test_a_charge_of_another_hotel_or_unknown_answers_404_on_patch(
    client: httpx.AsyncClient, two_hotels: TwoHotels, session_factory: SessionFactory
):
    headers_a = bearer_header(two_hotels.a.manager.token)
    foreign = (await charge_named(client, bearer_header(two_hotels.b.manager.token), "Mascota"))[
        "id"
    ]

    for charge_id in (foreign, 999999):
        response = await client.patch(
            charge_url(charge_id), json={"name": "Mía"}, headers=headers_a
        )
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
    stored = await rows(
        session_factory, f"SELECT name FROM extra_charge_types WHERE id = {foreign}"
    )
    assert stored[0]["name"] == "Mascota"


async def test_the_list_only_shows_the_charges_of_the_own_hotel(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    await create(client, bearer_header(two_hotels.b.manager.token), name="Solo de B")

    listed = (
        await client.get(EXTRA_CHARGES_URL, headers=bearer_header(two_hotels.a.manager.token))
    ).json()

    assert [charge["name"] for charge in listed] == INITIAL_NAMES
