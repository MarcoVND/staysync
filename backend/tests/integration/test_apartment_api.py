"""HU-09: the apartment is a room type with category `apartment` plus its room; it has no endpoints of its own.

Everything it needs already exists (HU-07 types, HU-08 rooms): these tests register one through
those endpoints and check that the same rules apply and the category only labels.
"""

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from backend.api.main import create_app
from backend.infrastructure.database.room_repository import SqlAlchemyRoomRepository
from tests.integration.conftest import CreateLocation, CreateRoom, CreateRoomType
from tests.integration.database_helpers import transaction
from tests.integration.users_helpers import SessionFactory, rows

ROOM_TYPES_URL = "/api/tipos-habitacion"
ROOMS_URL = "/api/habitaciones"
APARTMENT_TYPE = {
    "name": "Departamento Jardín",
    "category": "apartment",
    "included_capacity": 4,
    "max_capacity": 6,
    "base_price": "1800.00",
    "extra_person_price": "200.00",
}


async def register_apartment(
    client: httpx.AsyncClient, headers: dict[str, str], location_id: int, code: str = "Depto 1"
) -> tuple[dict, dict]:
    """The documented way: create the type with category apartment, then its room."""
    created_type = await client.post(ROOM_TYPES_URL, json=APARTMENT_TYPE, headers=headers)
    assert created_type.status_code == 201, created_type.text
    room_type = created_type.json()
    created_room = await client.post(
        ROOMS_URL,
        json={"code": code, "location_id": location_id, "room_type_id": room_type["id"]},
        headers=headers,
    )
    assert created_room.status_code == 201, created_room.text
    return room_type, created_room.json()


# --- Criterion: registered with name, location, included capacity, maximum capacity and rate ---


async def test_the_apartment_is_registered_with_a_type_and_its_room(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
):
    location_id = await create_location("Anexo")

    room_type, room = await register_apartment(client, manager_headers, location_id)

    assert (room_type["name"], room_type["included_capacity"], room_type["max_capacity"]) == (
        "Departamento Jardín",
        4,
        6,
    )
    assert room_type["base_price"] == "1800.00"
    assert room["code"] == "Depto 1"
    assert room["location"] == {"id": location_id, "name": "Anexo"}
    assert room["status"] == "available"
    assert room["is_active"] is True


async def test_the_api_has_no_endpoint_of_its_own_for_the_apartment(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    for path in ("/api/departamentos", "/api/apartments"):
        assert (await client.get(path, headers=manager_headers)).status_code == 404
    paths = create_app().openapi()["paths"]
    assert not [path for path in paths if "departamento" in path or "apartment" in path]


# --- Criterion: identified as «Departamento» wherever a room or type is shown ---


async def test_the_category_travels_with_the_room_and_with_the_type(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    location_id = await create_location("Anexo")
    room_type, apartment = await register_apartment(client, manager_headers, location_id)
    regular = await create_room(location_id, await create_room_type("Doble"), "101")

    rooms = (await client.get(ROOMS_URL, headers=manager_headers)).json()
    types = (await client.get(ROOM_TYPES_URL, headers=manager_headers)).json()

    categories = {room["id"]: room["room_type"]["category"] for room in rooms}
    assert categories == {apartment["id"]: "apartment", regular: "room"}
    assert {t["name"]: t["category"] for t in types} == {
        "Departamento Jardín": "apartment",
        "Doble": "room",
    }
    assert room_type["category"] == "apartment"


# --- Criterion: the same rules as a room; the category changes nothing but the label ---


async def test_the_apartment_follows_the_same_room_rules(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
):
    location_id = await create_location("Anexo")
    room_type, apartment = await register_apartment(client, manager_headers, location_id)

    repeated = await client.post(
        ROOMS_URL,
        json={"code": "DEPTO 1", "location_id": location_id, "room_type_id": room_type["id"]},
        headers=manager_headers,
    )
    capacity = await client.post(
        ROOM_TYPES_URL,
        json=APARTMENT_TYPE | {"name": "Otro", "max_capacity": 2},
        headers=manager_headers,
    )
    closed = await client.patch(
        f"{ROOMS_URL}/{apartment['id']}", json={"is_active": False}, headers=manager_headers
    )

    assert repeated.status_code == 409 and repeated.json()["code"] == "room_code_unavailable"
    assert capacity.status_code == 422 and "max_capacity" in capacity.json()["details"]
    assert closed.status_code == 200 and closed.json()["is_active"] is False


async def test_an_apartment_with_future_reservations_is_held_like_any_room(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    reserve,
):
    location_id = await create_location("Anexo")
    _, apartment = await register_apartment(client, manager_headers, location_id)
    reservation_id = await reserve(apartment["id"], status="in_house", folio="R-0042")

    response = await client.patch(
        f"{ROOMS_URL}/{apartment['id']}", json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "room_has_active_reservations"
    assert response.json()["details"] == {
        "reservations": [{"id": reservation_id, "folio": "R-0042"}]
    }


async def test_the_operable_rooms_query_returns_apartments_and_rooms_alike(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    app_engine: AsyncEngine,
    hotel_id: int,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    location_id = await create_location("Anexo")
    _, apartment = await register_apartment(client, manager_headers, location_id)
    regular = await create_room(location_id, await create_room_type("Doble"), "101")

    async with transaction(app_engine, hotel_id) as connection:
        operable = await SqlAlchemyRoomRepository(AsyncSession(bind=connection)).list_operable()

    assert {room.id for room in operable} == {apartment["id"], regular}


async def test_changing_the_category_of_a_type_only_changes_the_label(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_type_id = await create_room_type("Loft")
    room_id = await create_room(await create_location("Anexo"), room_type_id, "L1")

    response = await client.patch(
        f"{ROOM_TYPES_URL}/{room_type_id}", json={"category": "apartment"}, headers=manager_headers
    )  # no 409: nothing depends on the category

    assert response.status_code == 200 and response.json()["category"] == "apartment"
    room = next(r for r in (await client.get(ROOMS_URL, headers=manager_headers)).json())
    assert room["id"] == room_id and room["room_type"]["category"] == "apartment"
    stored = await rows(
        session_factory, f"SELECT is_active, status FROM rooms WHERE id = {room_id}"
    )
    assert (stored[0]["is_active"], stored[0]["status"]) == (True, "available")


@pytest.mark.parametrize("category", ["room", "apartment"])
async def test_both_categories_get_the_same_defaults(
    client: httpx.AsyncClient, manager_headers: dict[str, str], category: str
):
    response = await client.post(
        ROOM_TYPES_URL, json=APARTMENT_TYPE | {"category": category}, headers=manager_headers
    )

    assert response.status_code == 201
    assert response.json()["is_active"] is True
