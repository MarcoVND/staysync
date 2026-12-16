"""HU-07: the manager manages the room types of the hotel; the receptionist can read them."""

import asyncio

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateHotel,
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    bearer,
    login,
)
from tests.integration.users_helpers import SessionFactory, rows

ROOM_TYPES_URL = "/api/tipos-habitacion"
DOUBLE = {
    "name": "Doble",
    "category": "room",
    "description": "Dos camas matrimoniales",
    "included_capacity": 2,
    "max_capacity": 4,
    "base_price": "850.00",
    "extra_person_price": "150.00",
}


def room_type_url(room_type_id: int) -> str:
    return f"{ROOM_TYPES_URL}/{room_type_id}"


async def create(
    client: httpx.AsyncClient, headers: dict[str, str], **overrides: object
) -> httpx.Response:
    return await client.post(ROOM_TYPES_URL, json=DOUBLE | overrides, headers=headers)


async def audit_entries(session_factory: SessionFactory, action: str) -> list:
    return await rows(
        session_factory, f"SELECT * FROM audit_logs WHERE action = '{action}' ORDER BY id"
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


# --- Criterion: name, capacities, description, category, base price and extra person cost ---


async def test_the_manager_creates_a_room_type_with_every_field(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await create(client, manager_headers, name="  Doble ", description=" Dos camas ")

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "name": "Doble",
        "category": "room",
        "description": "Dos camas",
        "included_capacity": 2,
        "max_capacity": 4,
        "base_price": "850.00",
        "extra_person_price": "150.00",
        "is_active": True,
        "rooms_count": 0,
        "active_rooms_count": 0,
    }
    stored = (await rows(session_factory, f"SELECT * FROM room_types WHERE id = {body['id']}"))[0]
    assert (stored["name"], stored["category"], stored["description"]) == (
        "Doble",
        "room",
        "Dos camas",
    )
    assert str(stored["base_price"]) == "850.00"


async def test_prices_travel_as_decimal_strings_and_never_as_floats(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    created = await create(
        client,
        manager_headers,
        name="Económica",
        base_price=800,  # numbers are accepted too, and kept exact
        extra_person_price="99.5",
    )

    body = created.json()
    assert (body["base_price"], body["extra_person_price"]) == ("800.00", "99.50")
    listed = (await client.get(ROOM_TYPES_URL, headers=manager_headers)).json()
    assert isinstance(listed[0]["base_price"], str)


async def test_the_category_can_be_room_or_apartment_and_defaults_to_room(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    apartment = await create(client, manager_headers, name="Departamento", category="apartment")
    body = {k: v for k, v in DOUBLE.items() if k != "category"} | {"name": "Sin categoría"}
    default = await client.post(ROOM_TYPES_URL, json=body, headers=manager_headers)

    assert apartment.json()["category"] == "apartment"
    assert default.json()["category"] == "room"
    unknown = await create(client, manager_headers, name="Otra", category="villa")
    assert unknown.status_code == 422
    assert "category" in unknown.json()["details"]


async def test_the_description_and_the_extra_person_price_are_optional(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    body = {
        "name": "Sencilla",
        "included_capacity": 1,
        "max_capacity": 2,
        "base_price": "600",
    }

    response = await client.post(ROOM_TYPES_URL, json=body, headers=manager_headers)

    assert response.status_code == 201
    assert response.json()["description"] is None
    assert response.json()["extra_person_price"] == "0.00"


# --- Criterion: max capacity >= included, prices >= 0 (422) ---


@pytest.mark.parametrize(
    ("overrides", "field", "message"),
    [
        (
            {"included_capacity": 3, "max_capacity": 2},
            "max_capacity",
            "La capacidad máxima no puede ser menor que la incluida",
        ),
        (
            {"included_capacity": 0, "max_capacity": 2},
            "included_capacity",
            "La capacidad incluida debe ser al menos 1",
        ),
        ({"base_price": "-1"}, "base_price", "El precio base no puede ser negativo"),
        (
            {"extra_person_price": "-0.01"},
            "extra_person_price",
            "El costo por persona extra no puede ser negativo",
        ),
        ({"base_price": "10.999"}, "base_price", "Usa máximo 2 decimales"),
        ({"base_price": "mucho"}, "base_price", "Debe ser un número"),
        ({"base_price": "NaN"}, "base_price", "Debe ser un número"),
        ({"name": "   "}, "name", "Escribe el nombre del tipo de habitación"),
        ({"name": "x" * 81}, "name", "El nombre no puede tener más de 80 caracteres"),
        (
            {"description": "x" * 1001},
            "description",
            "La descripción no puede tener más de 1000 caracteres",
        ),
        ({"included_capacity": "dos"}, "included_capacity", "Debe ser un número entero"),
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
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["details"][field] == [message]
    assert await rows(session_factory, "SELECT id FROM room_types") == []
    assert await audit_entries(session_factory, "room_type_created") == []


async def test_a_missing_required_field_answers_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.post(
        ROOM_TYPES_URL, json={"name": "Solo nombre"}, headers=manager_headers
    )

    assert response.status_code == 422
    assert set(response.json()["details"]) == {"included_capacity", "max_capacity", "base_price"}


async def test_the_limits_are_accepted_max_equal_to_included_and_free_prices(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await create(
        client,
        manager_headers,
        included_capacity=2,
        max_capacity=2,
        base_price="0",
        extra_person_price="0.00",
    )

    assert response.status_code == 201


async def test_the_database_refuses_what_the_api_refuses(
    session_factory: SessionFactory, hotel_id: int
):
    for columns, values in (
        ("included_capacity, max_capacity, base_price", "3, 2, 100"),
        ("included_capacity, max_capacity, base_price", "0, 2, 100"),
        ("included_capacity, max_capacity, base_price", "1, 2, -1"),
        ("included_capacity, max_capacity, base_price, extra_person_price", "1, 2, 1, -1"),
    ):
        with pytest.raises(IntegrityError):
            async with session_factory() as session, session.begin():
                await session.execute(
                    text(
                        f"INSERT INTO room_types (hotel_id, name, {columns}) "
                        f"VALUES ({hotel_id}, 'X', {values})"
                    )
                )


# --- Criterion: the name is not repeated within the hotel ---


@pytest.mark.parametrize("duplicate", ["Doble", "doble", "  DOBLE  "])
async def test_a_repeated_name_answers_409_next_to_the_name_field_ignoring_case(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
    duplicate: str,
):
    await create_room_type("Doble")

    response = await create(client, manager_headers, name=duplicate)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "room_type_name_unavailable"
    assert body["details"] == {"name": ["Ya existe un tipo de habitación con ese nombre"]}
    assert len(await rows(session_factory, "SELECT id FROM room_types")) == 1


async def test_editing_to_the_name_of_another_type_answers_409_but_keeping_its_own_is_fine(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    await create_room_type("Doble")
    suite = await create_room_type("Suite")

    taken = await client.patch(
        room_type_url(suite), json={"name": "DOBLE"}, headers=manager_headers
    )
    own = await client.patch(room_type_url(suite), json={"name": "suite"}, headers=manager_headers)

    assert taken.status_code == 409
    assert taken.json()["details"] == {"name": ["Ya existe un tipo de habitación con ese nombre"]}
    assert own.status_code == 200 and own.json()["name"] == "suite"


async def test_two_simultaneous_requests_with_the_same_name_cannot_both_win(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    results = await asyncio.gather(
        *(create(client, manager_headers, name=name) for name in ("Doble", "DOBLE", "doble"))
    )

    assert sorted(response.status_code for response in results) == [201, 409, 409]
    assert len(await rows(session_factory, "SELECT id FROM room_types")) == 1


async def test_the_database_itself_refuses_a_name_that_differs_only_by_case(
    create_room_type: CreateRoomType,
):
    await create_room_type("Doble")

    with pytest.raises(IntegrityError, match="room_types_name_lower_uq"):
        await create_room_type("DOBLE")


async def test_another_hotel_may_use_the_same_name(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    await create_room_type("Doble", hotel=other_hotel_id)

    assert (await create(client, manager_headers, name="Doble")).status_code == 201


# --- Criterion: the list shows name, category, capacities, prices, rooms and status ---


async def test_the_list_shows_the_room_counts_and_hides_the_inactive_types_by_default(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    location = await create_location("Centro")
    doble = await create_room_type("Doble")
    await create_room_type("Antigua", is_active=False)
    await create_room(location, doble, "101")
    await create_room(location, doble, "102")
    await create_room(location, doble, "103", is_active=False)

    default = (await client.get(ROOM_TYPES_URL, headers=manager_headers)).json()
    everything = (
        await client.get(
            ROOM_TYPES_URL, params={"include_inactive": "true"}, headers=manager_headers
        )
    ).json()

    assert [
        (item["name"], item["rooms_count"], item["active_rooms_count"]) for item in default
    ] == [("Doble", 3, 2)]
    assert [(item["name"], item["is_active"]) for item in everything] == [
        ("Antigua", False),
        ("Doble", True),
    ]
    assert default[0]["base_price"] == "800.00"


async def test_the_list_only_shows_the_types_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
):
    mine = await create_room_type("Mía")
    other_hotel_id = await create_hotel("Hotel Secreto", "hotel-secreto")
    await create_room_type("Ajena", hotel=other_hotel_id)

    response = await client.get(
        ROOM_TYPES_URL, params={"include_inactive": "true"}, headers=manager_headers
    )

    assert [item["id"] for item in response.json()] == [mine]
    assert "Ajena" not in response.text


# --- Permissions: who reads, who writes ---


@pytest.mark.parametrize("role", [UserRole.MANAGER, UserRole.RECEPTIONIST])
async def test_the_manager_and_the_receptionist_read_the_active_room_types(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    role: UserRole,
):
    await create_room_type("Doble")
    await create_room_type("Antigua", is_active=False)
    headers = await headers_of(client, create_user, create_location, role)

    response = await client.get(ROOM_TYPES_URL, headers=headers)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Doble"]


async def test_housekeeping_cannot_read_the_room_types(
    client: httpx.AsyncClient, create_user: CreateUser, create_location: CreateLocation
):
    headers = await headers_of(client, create_user, create_location, UserRole.HOUSEKEEPING)

    response = await client.get(ROOM_TYPES_URL, headers=headers)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_writes_or_sees_the_inactive_room_types(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
    role: UserRole,
):
    headers = await headers_of(client, create_user, create_location, role)
    existing = await create_room_type("Doble")

    responses = [
        await client.post(ROOM_TYPES_URL, json=DOUBLE, headers=headers),
        await client.patch(room_type_url(existing), json={"name": "Hackeado"}, headers=headers),
        await client.patch(room_type_url(existing), json={"is_active": False}, headers=headers),
        await client.get(ROOM_TYPES_URL, params={"include_inactive": "true"}, headers=headers),
    ]

    assert [response.status_code for response in responses] == [403] * 4
    stored = await rows(
        session_factory, f"SELECT name, is_active FROM room_types WHERE id = {existing}"
    )
    assert (stored[0]["name"], stored[0]["is_active"]) == ("Doble", True)


async def test_the_endpoints_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.get(ROOM_TYPES_URL),
        await client.post(ROOM_TYPES_URL, json=DOUBLE),
        await client.patch(room_type_url(1), json={"name": "X"}),
    ]

    assert [response.status_code for response in responses] == [401] * 3


async def test_there_is_no_delete(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_room_type: CreateRoomType
):
    existing = await create_room_type("Doble")

    response = await client.delete(room_type_url(existing), headers=manager_headers)

    assert response.status_code == 405


async def test_a_type_of_another_hotel_or_unknown_answers_404_on_patch(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_room_type("Ajena", hotel=other_hotel_id)

    for room_type_id in (foreign, 999999):
        response = await client.patch(
            room_type_url(room_type_id), json={"name": "Mía"}, headers=manager_headers
        )
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"

    stored = await rows(session_factory, f"SELECT name FROM room_types WHERE id = {foreign}")
    assert stored[0]["name"] == "Ajena"


# --- Editing ---


async def test_a_partial_edit_changes_only_what_is_sent_and_audits_only_that(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Doble")

    response = await client.patch(
        room_type_url(room_type_id),
        json={"base_price": "950", "category": "apartment", "description": " Con cocineta "},
        headers=manager_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["base_price"], body["category"]) == ("Doble", "950.00", "apartment")
    assert body["description"] == "Con cocineta"
    (entry,) = await audit_entries(session_factory, "room_type_updated")
    assert entry["entity_type"] == "room_type" and entry["entity_id"] == room_type_id
    assert entry["old_values"] == {"base_price": "800.00", "category": "room", "description": None}
    assert entry["new_values"] == {
        "base_price": "950.00",
        "category": "apartment",
        "description": "Con cocineta",
    }


async def test_a_null_description_clears_it_but_a_null_name_is_ignored(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    created = (await create(client, manager_headers)).json()

    response = await client.patch(
        room_type_url(created["id"]),
        json={"description": None, "name": None},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert response.json()["description"] is None
    assert response.json()["name"] == "Doble"


async def test_an_edit_without_real_changes_writes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Doble")

    response = await client.patch(
        room_type_url(room_type_id),
        json={"name": " Doble ", "base_price": "800", "max_capacity": 4},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert (
        await rows(session_factory, "SELECT id FROM audit_logs WHERE entity_type = 'room_type'")
        == []
    )


async def test_an_edit_that_breaks_the_capacity_rule_answers_422_and_changes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Doble")  # included 2, max 4

    response = await client.patch(
        room_type_url(room_type_id), json={"included_capacity": 6}, headers=manager_headers
    )

    assert response.status_code == 422
    assert response.json()["details"] == {
        "max_capacity": ["La capacidad máxima no puede ser menor que la incluida"]
    }
    stored = await rows(
        session_factory, f"SELECT included_capacity FROM room_types WHERE id = {room_type_id}"
    )
    assert stored[0]["included_capacity"] == 2


# --- Criterion: a type with rooms is not deleted, only deactivated (409 while it has active rooms) ---


async def test_deactivating_and_reactivating_keep_the_record_and_are_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Doble")

    closed = await client.patch(
        room_type_url(room_type_id), json={"is_active": False}, headers=manager_headers
    )
    default_list = await client.get(ROOM_TYPES_URL, headers=manager_headers)
    reopened = await client.patch(
        room_type_url(room_type_id), json={"is_active": True}, headers=manager_headers
    )

    assert closed.status_code == 200 and closed.json()["is_active"] is False
    assert default_list.json() == []
    assert reopened.status_code == 200 and reopened.json()["is_active"] is True
    (deactivated,) = await audit_entries(session_factory, "room_type_deactivated")
    assert (deactivated["old_values"], deactivated["new_values"]) == (
        {"is_active": True},
        {"is_active": False},
    )
    assert len(await audit_entries(session_factory, "room_type_reactivated")) == 1


async def test_a_type_with_active_rooms_cannot_be_deactivated_until_they_are(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    location = await create_location("Centro")
    room_type_id = await create_room_type("Doble")
    room_id = await create_room(location, room_type_id, "101")
    await create_room(location, room_type_id, "102", is_active=False)

    blocked = await client.patch(
        room_type_url(room_type_id), json={"is_active": False}, headers=manager_headers
    )
    async with session_factory() as session, session.begin():
        await session.execute(text(f"UPDATE rooms SET is_active = false WHERE id = {room_id}"))
    allowed = await client.patch(
        room_type_url(room_type_id), json={"is_active": False}, headers=manager_headers
    )

    assert blocked.status_code == 409
    assert blocked.json() == {
        "code": "room_type_has_active_rooms",
        "message": "Desactiva primero sus habitaciones",
        "details": {"active_rooms": 1},
    }
    assert allowed.status_code == 200
    assert allowed.json()["is_active"] is False
    assert allowed.json()["rooms_count"] == 2  # the rooms stay assigned to their type
    assert len(await audit_entries(session_factory, "room_type_deactivated")) == 1


async def test_a_refused_deactivation_leaves_no_audit_entry_and_the_type_active(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Doble")
    await create_room(await create_location("Centro"), room_type_id, "101")

    await client.patch(
        room_type_url(room_type_id), json={"is_active": False}, headers=manager_headers
    )

    stored = await rows(
        session_factory, f"SELECT is_active FROM room_types WHERE id = {room_type_id}"
    )
    assert stored[0]["is_active"] is True
    assert await audit_entries(session_factory, "room_type_deactivated") == []


# --- Audit of the creation ---


async def test_the_creation_is_audited_with_the_actor_and_the_new_values(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    created = (await create(client, manager_headers)).json()

    (entry,) = await audit_entries(session_factory, "room_type_created")
    assert entry["entity_id"] == created["id"]
    assert entry["old_values"] is None
    assert entry["new_values"]["name"] == "Doble"
    assert entry["new_values"]["base_price"] == "850.00"
    assert entry["new_values"]["category"] == "room"
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert entry["user_id"] == manager[0]["id"]


async def test_a_refused_request_leaves_no_audit_entry(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await create(client, manager_headers)
    await create(client, manager_headers)

    assert len(await audit_entries(session_factory, "room_type_created")) == 1
