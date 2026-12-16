"""HU-06: the manager registers the locations of the hotel; every role can read them."""

import asyncio

import httpx
import pytest
from sqlalchemy import text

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

LOCATIONS_URL = "/api/locaciones"
NEW_LOCATION = {"name": "Torre Norte", "address": "Av. Reforma 100, Centro"}


def location_url(location_id: int) -> str:
    return f"{LOCATIONS_URL}/{location_id}"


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


# --- Criterion: a location has a name and an address; a hotel can have one or several ---


async def test_the_manager_creates_a_location_with_name_and_address(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    response = await client.post(
        LOCATIONS_URL,
        json={"name": "  Torre Norte ", "address": "  Av. Reforma 100, Centro "},
        headers=manager_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "name": "Torre Norte",
        "address": "Av. Reforma 100, Centro",
        "is_active": True,
        "active_rooms_count": 0,
    }
    stored = await rows(session_factory, f"SELECT * FROM locations WHERE id = {body['id']}")
    assert (stored[0]["name"], stored[0]["address"]) == ("Torre Norte", "Av. Reforma 100, Centro")


async def test_a_hotel_can_have_one_or_several_locations(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(LOCATIONS_URL, headers=manager_headers)).json() == []

    for name in ("Centro", "Playa", "Montaña"):
        created = await client.post(
            LOCATIONS_URL, json={"name": name, "address": "Calle 1"}, headers=manager_headers
        )
        assert created.status_code == 201

    listed = (await client.get(LOCATIONS_URL, headers=manager_headers)).json()
    assert [location["name"] for location in listed] == ["Centro", "Montaña", "Playa"]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"address": "Calle 1"}, "name"),
        ({"name": "Centro"}, "address"),
        ({"name": "   ", "address": "Calle 1"}, "name"),
        ({"name": "Centro", "address": "   "}, "address"),
        ({"name": "x" * 81, "address": "Calle 1"}, "name"),
        ({"name": "Centro", "address": "x" * 256}, "address"),
    ],
)
async def test_the_name_and_the_address_are_required_and_bounded(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    body: dict[str, str],
    field: str,
):
    response = await client.post(LOCATIONS_URL, json=body, headers=manager_headers)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    assert field in response.json()["details"]
    assert await rows(session_factory, "SELECT id FROM locations") == []
    assert await audit_entries(session_factory, "location_created") == []


# --- Criterion: the name is not repeated within the hotel ---


@pytest.mark.parametrize("duplicate", ["Centro", "centro", "  CENTRO  "])
async def test_a_repeated_name_answers_409_next_to_the_name_field_ignoring_case(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
    duplicate: str,
):
    await create_location("Centro")

    response = await client.post(
        LOCATIONS_URL, json={"name": duplicate, "address": "Otra"}, headers=manager_headers
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "location_name_unavailable"
    assert body["message"] == "Ya existe una locación con ese nombre"
    assert body["details"] == {"name": ["Ya existe una locación con ese nombre"]}
    assert len(await rows(session_factory, "SELECT id FROM locations")) == 1


async def test_editing_to_the_name_of_another_location_answers_409_but_keeping_its_own_is_fine(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
):
    await create_location("Centro")
    playa = await create_location("Playa")

    taken = await client.patch(
        location_url(playa), json={"name": "CENTRO"}, headers=manager_headers
    )
    own = await client.patch(
        location_url(playa), json={"name": "playa", "address": "Nueva"}, headers=manager_headers
    )

    assert taken.status_code == 409
    assert taken.json()["details"] == {"name": ["Ya existe una locación con ese nombre"]}
    assert own.status_code == 200
    assert own.json()["name"] == "playa"


async def test_two_simultaneous_requests_with_the_same_name_cannot_both_win(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    results = await asyncio.gather(
        *(
            client.post(
                LOCATIONS_URL, json={"name": name, "address": "Calle 1"}, headers=manager_headers
            )
            for name in ("Centro", "CENTRO", "centro")
        )
    )

    assert sorted(response.status_code for response in results) == [201, 409, 409]
    assert len(await rows(session_factory, "SELECT id FROM locations")) == 1


async def test_the_database_itself_refuses_a_name_that_differs_only_by_case(
    create_location: CreateLocation,
):
    from sqlalchemy.exc import IntegrityError

    await create_location("Centro")

    with pytest.raises(IntegrityError, match="locations_name_lower_uq"):
        await create_location("CENTRO")


async def test_another_hotel_may_use_the_same_name(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    await create_location("Centro", hotel=other_hotel_id)

    response = await client.post(
        LOCATIONS_URL, json={"name": "Centro", "address": "Calle 1"}, headers=manager_headers
    )

    assert response.status_code == 201


# --- Criterion: the list shows name, address, active rooms and status ---


async def test_the_list_shows_the_address_the_active_rooms_count_and_the_status(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    centro = await create_location("Centro")
    playa = await create_location("Playa")
    room_type = await create_room_type()
    await create_room(centro, room_type, "101")
    await create_room(centro, room_type, "102")
    await create_room(centro, room_type, "103", is_active=False)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE locations SET is_active = false WHERE id = :id"), {"id": playa}
        )

    default = (await client.get(LOCATIONS_URL, headers=manager_headers)).json()
    everything = (
        await client.get(
            LOCATIONS_URL, params={"include_inactive": "true"}, headers=manager_headers
        )
    ).json()

    assert default == [
        {
            "id": centro,
            "name": "Centro",
            "address": "Calle 1",
            "is_active": True,
            "active_rooms_count": 2,
        }
    ]
    assert [
        (item["name"], item["is_active"], item["active_rooms_count"]) for item in everything
    ] == [
        ("Centro", True, 2),
        ("Playa", False, 0),
    ]


async def test_the_list_only_shows_the_locations_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
):
    mine = await create_location("Mía")
    other_hotel_id = await create_hotel("Hotel Secreto", "hotel-secreto")
    await create_location("Ajena", hotel=other_hotel_id)

    response = await client.get(
        LOCATIONS_URL, params={"include_inactive": "true"}, headers=manager_headers
    )

    assert [item["id"] for item in response.json()] == [mine]
    assert "Ajena" not in response.text


# --- Criterion: read for the three roles, write only for the manager ---


@pytest.mark.parametrize("role", list(UserRole))
async def test_every_role_reads_the_active_locations(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    role: UserRole,
):
    headers = await headers_of(client, create_user, create_location, role)

    response = await client.get(LOCATIONS_URL, headers=headers)

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == ["Sede del personal"]


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_only_the_manager_writes_or_sees_the_inactive_locations(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    session_factory: SessionFactory,
    role: UserRole,
):
    headers = await headers_of(client, create_user, create_location, role)
    existing = await create_location("Centro")

    responses = [
        await client.post(LOCATIONS_URL, json=NEW_LOCATION, headers=headers),
        await client.patch(location_url(existing), json={"name": "Hackeada"}, headers=headers),
        await client.patch(location_url(existing), json={"is_active": False}, headers=headers),
        await client.get(LOCATIONS_URL, params={"include_inactive": "true"}, headers=headers),
    ]

    assert [response.status_code for response in responses] == [403] * 4
    assert {response.json()["code"] for response in responses} == {"forbidden"}
    stored = await rows(
        session_factory, f"SELECT name, is_active FROM locations WHERE id = {existing}"
    )
    assert (stored[0]["name"], stored[0]["is_active"]) == ("Centro", True)


async def test_the_endpoints_need_a_session(client: httpx.AsyncClient):
    responses = [
        await client.get(LOCATIONS_URL),
        await client.post(LOCATIONS_URL, json=NEW_LOCATION),
        await client.patch(location_url(1), json={"name": "X"}),
    ]

    assert [response.status_code for response in responses] == [401] * 3


async def test_there_is_no_delete(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
):
    existing = await create_location("Centro")

    response = await client.delete(location_url(existing), headers=manager_headers)

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


# --- Criterion: cross-hotel records answer 404 ---


async def test_a_location_of_another_hotel_or_unknown_answers_404_on_patch(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_location("Ajena", hotel=other_hotel_id)

    for location_id in (foreign, 999999):
        response = await client.patch(
            location_url(location_id), json={"name": "Mía"}, headers=manager_headers
        )
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"

    stored = await rows(session_factory, f"SELECT name FROM locations WHERE id = {foreign}")
    assert stored[0]["name"] == "Ajena"


# --- Editing ---


async def test_a_partial_edit_changes_only_what_is_sent_and_audits_only_that(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")

    response = await client.patch(
        location_url(location_id), json={"address": "  Calle Nueva 5 "}, headers=manager_headers
    )

    assert response.status_code == 200
    assert (response.json()["name"], response.json()["address"]) == ("Centro", "Calle Nueva 5")
    (entry,) = await audit_entries(session_factory, "location_updated")
    assert entry["entity_type"] == "location"
    assert entry["entity_id"] == location_id
    assert entry["old_values"] == {"address": "Calle 1"}
    assert entry["new_values"] == {"address": "Calle Nueva 5"}


async def test_an_edit_without_real_changes_writes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")

    response = await client.patch(
        location_url(location_id),
        json={"name": " Centro ", "address": "Calle 1"},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert (
        await rows(session_factory, "SELECT id FROM audit_logs WHERE entity_type = 'location'")
        == []
    )


@pytest.mark.parametrize(
    ("body", "field"),
    [({"name": "   "}, "name"), ({"address": "  "}, "address"), ({"name": "x" * 81}, "name")],
)
async def test_an_edit_with_invalid_fields_answers_422(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    body: dict[str, str],
    field: str,
):
    location_id = await create_location("Centro")

    response = await client.patch(location_url(location_id), json=body, headers=manager_headers)

    assert response.status_code == 422
    assert field in response.json()["details"]


# --- Criterion: no delete; a location with rooms or reservations is only deactivated ---


async def test_deactivating_and_reactivating_keep_the_record_and_are_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")

    closed = await client.patch(
        location_url(location_id), json={"is_active": False}, headers=manager_headers
    )
    default_list = await client.get(LOCATIONS_URL, headers=manager_headers)
    reopened = await client.patch(
        location_url(location_id), json={"is_active": True}, headers=manager_headers
    )

    assert closed.status_code == 200 and closed.json()["is_active"] is False
    assert default_list.json() == []
    assert reopened.status_code == 200 and reopened.json()["is_active"] is True
    (deactivated,) = await audit_entries(session_factory, "location_deactivated")
    assert (deactivated["old_values"], deactivated["new_values"]) == (
        {"is_active": True},
        {"is_active": False},
    )
    (reactivated,) = await audit_entries(session_factory, "location_reactivated")
    assert reactivated["new_values"] == {"is_active": True}


async def test_a_location_with_active_rooms_cannot_be_deactivated_until_they_are(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")
    room_type = await create_room_type()
    room_id = await create_room(location_id, room_type, "101")

    blocked = await client.patch(
        location_url(location_id), json={"is_active": False}, headers=manager_headers
    )
    async with session_factory() as session, session.begin():
        await session.execute(text(f"UPDATE rooms SET is_active = false WHERE id = {room_id}"))
    allowed = await client.patch(
        location_url(location_id), json={"is_active": False}, headers=manager_headers
    )

    assert blocked.status_code == 409
    assert blocked.json() == {
        "code": "location_has_active_rooms",
        "message": "Desactiva primero sus habitaciones",
        "details": {"active_rooms": 1},
    }
    assert allowed.status_code == 200
    assert allowed.json()["is_active"] is False


async def test_a_location_with_active_housekeeping_staff_cannot_be_deactivated(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_user: CreateUser,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")
    await create_user(email="rosa@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id)
    await create_user(email="eva@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id)
    await create_user(
        email="baja@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id, is_active=False
    )

    blocked = await client.patch(
        location_url(location_id), json={"is_active": False}, headers=manager_headers
    )

    assert blocked.status_code == 409
    body = blocked.json()
    assert body["code"] == "location_has_housekeeping_users"
    assert body["details"] == {"housekeeping_users": 2}
    assert "2 personas de limpieza activas asignadas" in body["message"]
    stored = await rows(
        session_factory, f"SELECT is_active FROM locations WHERE id = {location_id}"
    )
    assert stored[0]["is_active"] is True
    assert await audit_entries(session_factory, "location_deactivated") == []


async def test_a_deactivated_location_with_reservations_history_keeps_its_rooms(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    location_id = await create_location("Centro")
    room_id = await create_room(location_id, await create_room_type(), "101", is_active=False)

    await client.patch(
        location_url(location_id), json={"is_active": False}, headers=manager_headers
    )

    stored = await rows(session_factory, f"SELECT location_id FROM rooms WHERE id = {room_id}")
    assert stored[0]["location_id"] == location_id


# --- Audit of the creation ---


async def test_the_creation_is_audited_with_the_actor_and_the_new_values(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    created = (await client.post(LOCATIONS_URL, json=NEW_LOCATION, headers=manager_headers)).json()

    (entry,) = await audit_entries(session_factory, "location_created")
    assert entry["entity_id"] == created["id"]
    assert entry["old_values"] is None
    assert entry["new_values"] == {**NEW_LOCATION, "is_active": True}
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert entry["user_id"] == manager[0]["id"]


async def test_a_refused_request_leaves_no_audit_entry(
    client: httpx.AsyncClient, manager_headers: dict[str, str], session_factory: SessionFactory
):
    await client.post(LOCATIONS_URL, json=NEW_LOCATION, headers=manager_headers)
    await client.post(LOCATIONS_URL, json=NEW_LOCATION, headers=manager_headers)

    assert len(await audit_entries(session_factory, "location_created")) == 1


# --- The location form of HU-03 keeps working ---


async def test_the_users_form_still_gets_the_active_locations_with_id_and_name(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    open_id = await create_location("Abierta")
    closed_id = await create_location("Cerrada")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(f"UPDATE locations SET is_active = false WHERE id = {closed_id}")
        )

    listed = (await client.get(LOCATIONS_URL, headers=manager_headers)).json()

    assert [(item["id"], item["name"]) for item in listed] == [(open_id, "Abierta")]


# --- Criterion: every room belongs to a location of the hotel ---


async def test_a_room_cannot_exist_without_a_location_nor_in_one_of_another_hotel(
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    from sqlalchemy.exc import IntegrityError

    room_type = await create_room_type()
    other_hotel_id = await create_hotel("Hotel B", "hotel-b")
    foreign_location = await create_location("Ajena", hotel=other_hotel_id)

    for location_id in (None, foreign_location):
        with pytest.raises(IntegrityError):
            async with session_factory() as session, session.begin():
                await session.execute(
                    text(
                        "INSERT INTO rooms (hotel_id, location_id, room_type_id, code) "
                        "SELECT hotel_id, :location_id, id, '101' FROM room_types WHERE id = :type"
                    ),
                    {"location_id": location_id, "type": room_type},
                )
