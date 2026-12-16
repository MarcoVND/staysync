"""HU-08: the manager registers the rooms of each location; every role can read them."""

import asyncio
from datetime import date

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from backend.domain.users import UserRole
from backend.infrastructure.database.room_repository import SqlAlchemyRoomRepository
from tests.integration.conftest import (
    CreateHotel,
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    bearer,
    login,
)
from tests.integration.database_helpers import transaction
from tests.integration.users_helpers import SessionFactory, rows

ROOMS_URL = "/api/habitaciones"
# The fake clock of the tests is 2026-01-01 08:00 UTC, so «today» for the hotel is 2026-01-01.
PAST = (date(2025, 12, 20), date(2025, 12, 28))
ENDS_TODAY = (date(2025, 12, 30), date(2026, 1, 1))
FUTURE = (date(2026, 2, 10), date(2026, 2, 12))
IN_PROGRESS = (date(2025, 12, 31), date(2026, 1, 3))


def room_url(room_id: int) -> str:
    return f"{ROOMS_URL}/{room_id}"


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


class Hotel:
    """A location and a room type, ready to receive rooms."""

    def __init__(self, location_id: int, room_type_id: int) -> None:
        self.location_id = location_id
        self.room_type_id = room_type_id

    def body(self, **overrides: object) -> dict[str, object]:
        return {
            "code": "101",
            "location_id": self.location_id,
            "room_type_id": self.room_type_id,
        } | overrides


@pytest.fixture
async def hotel(create_location: CreateLocation, create_room_type: CreateRoomType) -> Hotel:
    return Hotel(await create_location("Centro"), await create_room_type("Doble"))


@pytest.fixture
def reserve(session_factory: SessionFactory, hotel_id: int):
    """Insert (as the owner) a reservation holding `room_id` for the dates; returns its id."""
    counter = 0

    async def _reserve(
        room_id: int,
        stay: tuple[date, date] = FUTURE,
        status: str = "confirmed",
        released: bool = False,
        folio: str | None = None,
    ) -> int:
        nonlocal counter
        counter += 1
        async with session_factory() as session, session.begin():
            params = {"hotel_id": hotel_id, "folio": folio or f"R-{counter:04d}"}
            guest_id = (
                await session.execute(
                    text(
                        "INSERT INTO guests (hotel_id, full_name, phone) "
                        "VALUES (:hotel_id, 'Huésped', '5551234567') RETURNING id"
                    ),
                    params,
                )
            ).scalar_one()
            user_id = (
                await session.execute(
                    text(
                        "INSERT INTO users (hotel_id, full_name, email, role) "
                        f"VALUES (:hotel_id, 'Gerente', 'creador{counter}@hotel.mx', 'manager') "
                        "RETURNING id"
                    ),
                    params,
                )
            ).scalar_one()
            cancellation = "'guest_request'" if status == "cancelled" else "NULL"
            reservation_id = (
                await session.execute(
                    text(
                        "INSERT INTO reservations (hotel_id, folio, guest_id, status, "
                        "deposit_percentage, created_by, cancellation_type) VALUES "
                        "(:hotel_id, :folio, :guest_id, CAST(:status AS reservation_status), 50, "
                        f":user_id, {cancellation}) RETURNING id"
                    ),
                    params | {"guest_id": guest_id, "user_id": user_id, "status": status},
                )
            ).scalar_one()
            await session.execute(
                text(
                    "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, "
                    "check_in_date, check_out_date, guests_count, released_at) VALUES "
                    "(:hotel_id, :reservation_id, :room_id, :check_in, :check_out, 1, "
                    "CASE WHEN :released THEN now() END)"
                ),
                params
                | {
                    "reservation_id": reservation_id,
                    "room_id": room_id,
                    "check_in": stay[0],
                    "check_out": stay[1],
                    "released": released,
                },
            )
            return reservation_id

    return _reserve


# --- Criterion: a room has a number or name, a location and a type; it starts «Disponible» ---


async def test_the_manager_creates_a_room_that_starts_available_and_active(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
):
    response = await client.post(
        ROOMS_URL,
        json=hotel.body(code="  101A ", notes=" Vista al jardín "),
        headers=manager_headers,
    )

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "code": "101A",
        "location": {"id": hotel.location_id, "name": "Centro"},
        "room_type": {"id": hotel.room_type_id, "name": "Doble", "category": "room"},
        "status": "available",
        "is_active": True,
        "notes": "Vista al jardín",
    }
    stored = (await rows(session_factory, f"SELECT * FROM rooms WHERE id = {body['id']}"))[0]
    assert (stored["code"], stored["status"], stored["is_active"]) == ("101A", "available", True)


async def test_a_client_cannot_choose_the_status_of_a_new_room(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    response = await client.post(
        ROOMS_URL, json=hotel.body(status="occupied", is_active=False), headers=manager_headers
    )

    assert response.status_code == 201
    assert response.json()["status"] == "available"
    assert response.json()["is_active"] is True


async def test_the_status_is_not_editable_through_the_api(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101", status="dirty")

    response = await client.patch(
        room_url(room_id), json={"status": "available", "notes": "Revisar"}, headers=manager_headers
    )

    assert response.status_code == 200
    assert response.json()["status"] == "dirty"
    stored = await rows(session_factory, f"SELECT status FROM rooms WHERE id = {room_id}")
    assert stored[0]["status"] == "dirty"


async def test_the_notes_are_optional(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    response = await client.post(ROOMS_URL, json=hotel.body(), headers=manager_headers)

    assert response.status_code == 201
    assert response.json()["notes"] is None


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"code": ""}, "code"),
        ({"code": "   "}, "code"),
        ({"code": "x" * 31}, "code"),
        ({"notes": "n" * 1001}, "notes"),
        ({"location_id": "abc"}, "location_id"),
        ({"room_type_id": None}, "room_type_id"),
    ],
)
async def test_invalid_fields_answer_422_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
    overrides: dict[str, object],
    field: str,
):
    response = await client.post(ROOMS_URL, json=hotel.body(**overrides), headers=manager_headers)

    assert response.status_code == 422
    assert field in response.json()["details"]
    assert await rows(session_factory, "SELECT id FROM rooms") == []


# --- Technical criterion: the location and the type must be active and of the hotel (422) ---


async def test_the_location_must_be_active_and_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    session_factory: SessionFactory,
):
    other_hotel = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_location("Ajena", hotel=other_hotel)
    closed = await create_location("Cerrada")
    async with session_factory() as session, session.begin():
        await session.execute(text(f"UPDATE locations SET is_active = false WHERE id = {closed}"))

    for location_id in (foreign, closed, 999999):
        response = await client.post(
            ROOMS_URL, json=hotel.body(location_id=location_id), headers=manager_headers
        )
        assert response.status_code == 422
        assert response.json()["details"] == {
            "location_id": ["Selecciona una locación activa del hotel"]
        }
    assert await rows(session_factory, "SELECT id FROM rooms") == []


async def test_the_room_type_must_be_active_and_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_hotel: CreateHotel,
    create_room_type: CreateRoomType,
    session_factory: SessionFactory,
):
    other_hotel = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_room_type("Ajeno", hotel=other_hotel)
    closed = await create_room_type("Cerrado", is_active=False)

    for room_type_id in (foreign, closed, 999999):
        response = await client.post(
            ROOMS_URL, json=hotel.body(room_type_id=room_type_id), headers=manager_headers
        )
        assert response.status_code == 422
        assert response.json()["details"] == {
            "room_type_id": ["Selecciona un tipo de habitación activo del hotel"]
        }
    assert await rows(session_factory, "SELECT id FROM rooms") == []


async def test_a_room_cannot_be_moved_to_an_inactive_location_or_type(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    closed_location = await create_location("Cerrada")
    closed_type = await create_room_type("Cerrado")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(f"UPDATE locations SET is_active = false WHERE id = {closed_location}")
        )
        await session.execute(
            text(f"UPDATE room_types SET is_active = false WHERE id = {closed_type}")
        )

    on_location = await client.patch(
        room_url(room_id), json={"location_id": closed_location}, headers=manager_headers
    )
    on_type = await client.patch(
        room_url(room_id), json={"room_type_id": closed_type}, headers=manager_headers
    )

    assert on_location.status_code == on_type.status_code == 422
    assert "location_id" in on_location.json()["details"]
    assert "room_type_id" in on_type.json()["details"]


async def test_reactivating_a_room_whose_location_is_closed_answers_422(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101", is_active=False)
    async with session_factory() as session, session.begin():
        await session.execute(
            text(f"UPDATE locations SET is_active = false WHERE id = {hotel.location_id}")
        )

    response = await client.patch(
        room_url(room_id), json={"is_active": True}, headers=manager_headers
    )

    assert response.status_code == 422
    assert "location_id" in response.json()["details"]


# --- Criterion: the code is not repeated within the same location (409, any letter case) ---


async def test_a_repeated_code_in_the_same_location_answers_409_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
):
    await client.post(ROOMS_URL, json=hotel.body(code="Suite 1"), headers=manager_headers)

    for code in ("Suite 1", "SUITE 1", " suite 1 "):
        response = await client.post(ROOMS_URL, json=hotel.body(code=code), headers=manager_headers)
        assert response.status_code == 409
        body = response.json()
        assert body["code"] == "room_code_unavailable"
        assert body["details"] == {
            "code": ["Ya existe una habitación con ese número o nombre en la locación"]
        }
    assert len(await rows(session_factory, "SELECT id FROM rooms")) == 1


async def test_the_same_code_in_another_location_is_allowed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
):
    other_location = await create_location("Torre Norte")
    first = await client.post(ROOMS_URL, json=hotel.body(code="101"), headers=manager_headers)

    second = await client.post(
        ROOMS_URL, json=hotel.body(code="101", location_id=other_location), headers=manager_headers
    )

    assert first.status_code == second.status_code == 201


async def test_a_refused_duplicate_leaves_no_audit_entry(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
):
    await client.post(ROOMS_URL, json=hotel.body(), headers=manager_headers)
    await client.post(ROOMS_URL, json=hotel.body(), headers=manager_headers)

    assert len(await audit_entries(session_factory, "room_created")) == 1


async def test_editing_to_the_code_of_another_room_answers_409_but_keeping_its_own_is_fine(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
):
    await create_room(hotel.location_id, hotel.room_type_id, "101")
    second = await create_room(hotel.location_id, hotel.room_type_id, "102")

    taken = await client.patch(room_url(second), json={"code": "101"}, headers=manager_headers)
    own = await client.patch(room_url(second), json={"code": "102 "}, headers=manager_headers)
    recased = await client.patch(room_url(second), json={"code": "102b"}, headers=manager_headers)

    assert taken.status_code == 409
    assert taken.json()["details"] == {
        "code": ["Ya existe una habitación con ese número o nombre en la locación"]
    }
    assert own.status_code == 200
    assert recased.status_code == 200 and recased.json()["code"] == "102b"


async def test_moving_a_room_to_a_location_that_has_its_code_answers_409(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room: CreateRoom,
):
    other_location = await create_location("Torre Norte")
    await create_room(other_location, hotel.room_type_id, "101")
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")

    response = await client.patch(
        room_url(room_id), json={"location_id": other_location}, headers=manager_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "room_code_unavailable"


async def test_two_simultaneous_requests_with_the_same_code_cannot_both_win(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
):
    results = await asyncio.gather(
        *(
            client.post(ROOMS_URL, json=hotel.body(code=code), headers=manager_headers)
            for code in ("Suite", "SUITE", "suite")
        )
    )

    assert sorted(response.status_code for response in results) == [201, 409, 409]
    assert len(await rows(session_factory, "SELECT id FROM rooms")) == 1


async def test_the_database_itself_refuses_a_code_that_differs_only_by_case(
    hotel: Hotel, create_room: CreateRoom
):
    await create_room(hotel.location_id, hotel.room_type_id, "Suite")

    with pytest.raises(IntegrityError, match="rooms_code_lower_uq"):
        await create_room(hotel.location_id, hotel.room_type_id, "SUITE")


# --- Listing and filters ---


async def test_the_list_carries_code_location_type_category_and_status_ordered_by_location(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    north = await create_location("Anexo")
    apartment = await create_room_type("Departamento", category="apartment")
    await create_room(hotel.location_id, hotel.room_type_id, "10")
    await create_room(hotel.location_id, hotel.room_type_id, "9", status="occupied")
    await create_room(north, apartment, "Depto A")

    response = await client.get(ROOMS_URL, headers=manager_headers)

    assert response.status_code == 200
    rooms = response.json()
    assert [(r["location"]["name"], r["code"]) for r in rooms] == [
        ("Anexo", "Depto A"),
        ("Centro", "9"),
        ("Centro", "10"),
    ]
    assert rooms[0]["room_type"] == {
        "id": apartment,
        "name": "Departamento",
        "category": "apartment",
    }
    assert [r["status"] for r in rooms] == ["available", "occupied", "available"]


async def test_the_list_filters_by_location_type_and_status(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    north = await create_location("Torre Norte")
    suite = await create_room_type("Suite")
    await create_room(hotel.location_id, hotel.room_type_id, "101")
    await create_room(hotel.location_id, suite, "102", status="dirty")
    await create_room(north, suite, "201")

    async def codes(**params: object) -> list[str]:
        response = await client.get(ROOMS_URL, params=params, headers=manager_headers)  # type: ignore[arg-type]
        assert response.status_code == 200
        return [room["code"] for room in response.json()]

    assert await codes(location_id=north) == ["201"]
    assert await codes(room_type_id=suite) == ["102", "201"]
    assert await codes(status="dirty") == ["102"]
    assert await codes(location_id=hotel.location_id, room_type_id=suite) == ["102"]
    assert await codes(location_id=north, status="dirty") == []
    unknown = await client.get(ROOMS_URL, params={"status": "broken"}, headers=manager_headers)
    assert unknown.status_code == 422


async def test_inactive_rooms_are_listed_only_when_the_manager_asks_for_them(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
):
    await create_room(hotel.location_id, hotel.room_type_id, "101")
    await create_room(hotel.location_id, hotel.room_type_id, "102", is_active=False)

    default = await client.get(ROOMS_URL, headers=manager_headers)
    everything = await client.get(
        ROOMS_URL, params={"include_inactive": True}, headers=manager_headers
    )

    assert [room["code"] for room in default.json()] == ["101"]
    assert [(r["code"], r["is_active"]) for r in everything.json()] == [
        ("101", True),
        ("102", False),
    ]


async def test_the_list_hides_the_rooms_of_other_hotels(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    other_hotel = await create_hotel("Hotel B", "hotel-b")
    foreign_location = await create_location("Ajena", hotel=other_hotel)
    foreign_type = await create_room_type("Ajeno", hotel=other_hotel)
    await create_room(foreign_location, foreign_type, "999", hotel=other_hotel)
    await create_room(hotel.location_id, hotel.room_type_id, "101")

    response = await client.get(
        ROOMS_URL, params={"include_inactive": True}, headers=manager_headers
    )

    assert [room["code"] for room in response.json()] == ["101"]


async def test_a_room_of_another_hotel_cannot_be_edited_and_looks_unknown(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    other_hotel = await create_hotel("Hotel B", "hotel-b")
    foreign = await create_room(
        await create_location("Ajena", hotel=other_hotel),
        await create_room_type("Ajeno", hotel=other_hotel),
        "999",
        hotel=other_hotel,
    )

    for room_id in (foreign, 999999):
        response = await client.patch(
            room_url(room_id), json={"code": "Mía"}, headers=manager_headers
        )
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"
    stored = await rows(session_factory, f"SELECT code FROM rooms WHERE id = {foreign}")
    assert stored[0]["code"] == "999"


# --- Permissions: read for the three roles, write for the manager ---


@pytest.mark.parametrize("role", [UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING])
async def test_other_roles_read_the_rooms_but_cannot_write_them(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    hotel: Hotel,
    create_room: CreateRoom,
    role: UserRole,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    headers = await headers_of(client, create_user, create_location, role)

    listed = await client.get(ROOMS_URL, headers=headers)
    created = await client.post(ROOMS_URL, json=hotel.body(code="102"), headers=headers)
    edited = await client.patch(room_url(room_id), json={"code": "X"}, headers=headers)
    with_inactive = await client.get(ROOMS_URL, params={"include_inactive": True}, headers=headers)

    assert listed.status_code == 200 and len(listed.json()) == 1
    assert created.status_code == edited.status_code == with_inactive.status_code == 403


async def test_the_endpoints_require_a_session(client: httpx.AsyncClient, hotel: Hotel):
    assert (await client.get(ROOMS_URL)).status_code == 401
    assert (await client.post(ROOMS_URL, json=hotel.body())).status_code == 401
    assert (await client.patch(room_url(1), json={"code": "X"})).status_code == 401


# --- Editing and audit ---


async def test_a_partial_edit_changes_only_what_is_sent_and_audits_only_that(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    suite = await create_room_type("Suite")
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")

    response = await client.patch(
        room_url(room_id),
        json={"room_type_id": suite, "notes": " Esquina "},
        headers=manager_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["code"], body["room_type"]["name"], body["notes"]) == ("101", "Suite", "Esquina")
    (entry,) = await audit_entries(session_factory, "room_updated")
    assert entry["entity_type"] == "room" and entry["entity_id"] == room_id
    assert entry["old_values"] == {"room_type_id": hotel.room_type_id, "notes": None}
    assert entry["new_values"] == {"room_type_id": suite, "notes": "Esquina"}


async def test_a_null_note_clears_it_but_a_null_code_is_ignored(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
):
    created = (
        await client.post(ROOMS_URL, json=hotel.body(notes="Algo"), headers=manager_headers)
    ).json()

    response = await client.patch(
        room_url(created["id"]), json={"notes": None, "code": None}, headers=manager_headers
    )

    assert response.status_code == 200
    assert response.json()["notes"] is None and response.json()["code"] == "101"


async def test_an_edit_without_real_changes_writes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")

    response = await client.patch(
        room_url(room_id),
        json={"code": " 101 ", "location_id": hotel.location_id, "is_active": True},
        headers=manager_headers,
    )

    assert response.status_code == 200
    assert await rows(session_factory, "SELECT id FROM audit_logs WHERE entity_type = 'room'") == []


async def test_the_creation_is_audited_with_the_actor_and_the_new_values(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: SessionFactory,
):
    created = (await client.post(ROOMS_URL, json=hotel.body(), headers=manager_headers)).json()

    (entry,) = await audit_entries(session_factory, "room_created")
    assert entry["entity_id"] == created["id"] and entry["old_values"] is None
    assert entry["new_values"] == {
        "code": "101",
        "location_id": hotel.location_id,
        "room_type_id": hotel.room_type_id,
        "notes": None,
        "is_active": True,
    }
    manager = await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    assert entry["user_id"] == manager[0]["id"]


# --- Criterion: an inactive room does not appear in availability ---


async def test_deactivating_and_reactivating_keep_the_record_and_are_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")

    closed = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )
    default_list = await client.get(ROOMS_URL, headers=manager_headers)
    reopened = await client.patch(
        room_url(room_id), json={"is_active": True}, headers=manager_headers
    )

    assert closed.status_code == 200 and closed.json()["is_active"] is False
    assert default_list.json() == []
    assert reopened.status_code == 200 and reopened.json()["is_active"] is True
    (deactivated,) = await audit_entries(session_factory, "room_deactivated")
    assert (deactivated["old_values"], deactivated["new_values"]) == (
        {"is_active": True},
        {"is_active": False},
    )
    assert len(await audit_entries(session_factory, "room_reactivated")) == 1


async def test_the_operable_rooms_query_never_returns_inactive_rooms(
    app_engine: AsyncEngine,
    hotel_id: int,
    hotel: Hotel,
    create_location: CreateLocation,
    create_room: CreateRoom,
):
    north = await create_location("Torre Norte")
    active = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await create_room(hotel.location_id, hotel.room_type_id, "102", is_active=False)
    north_room = await create_room(north, hotel.room_type_id, "201")

    async with transaction(app_engine, hotel_id) as connection:
        session = AsyncSession(bind=connection)
        repository = SqlAlchemyRoomRepository(session)
        operable = await repository.list_operable()
        operable_in_north = await repository.list_operable(location_id=north)

    assert [room.id for room in operable] == [active, north_room]  # by location name, then code
    assert all(room.is_active for room in operable)
    assert [room.id for room in operable_in_north] == [north_room]


# --- Criterion: deactivating a room with future active reservations answers 409 with the folios ---


async def test_a_room_with_future_active_reservations_cannot_be_deactivated(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
    session_factory: SessionFactory,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    pending = await reserve(room_id, FUTURE, "pending_deposit", folio="R-0002")
    in_house = await reserve(room_id, IN_PROGRESS, "in_house", folio="R-0001")

    response = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 409
    assert response.json() == {
        "code": "room_has_active_reservations",
        "message": "No se puede desactivar: tiene reservaciones futuras activas",
        "details": {
            "reservations": [
                {"id": in_house, "folio": "R-0001"},
                {"id": pending, "folio": "R-0002"},
            ]
        },
    }
    stored = await rows(session_factory, f"SELECT is_active FROM rooms WHERE id = {room_id}")
    assert stored[0]["is_active"] is True
    assert await audit_entries(session_factory, "room_deactivated") == []


@pytest.mark.parametrize("status", ["pending_deposit", "confirmed", "in_house"])
async def test_every_alive_reservation_status_blocks_the_deactivation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
    status: str,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await reserve(room_id, FUTURE, status)

    response = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    ("status", "stay", "released"),
    [
        ("completed", FUTURE, False),
        ("cancelled", FUTURE, False),
        ("no_show", FUTURE, False),
        ("confirmed", PAST, False),
        ("confirmed", ENDS_TODAY, False),
        ("confirmed", FUTURE, True),
    ],
)
async def test_reservations_that_let_the_room_go_do_not_block_the_deactivation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
    status: str,
    stay: tuple[date, date],
    released: bool,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await reserve(room_id, stay, status, released=released)

    response = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False


async def test_only_the_reservations_of_that_room_block_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    other_room = await create_room(hotel.location_id, hotel.room_type_id, "102")
    await reserve(other_room, FUTURE)

    response = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )

    assert response.status_code == 200


async def test_a_reservation_with_two_rooms_is_listed_once(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await reserve(room_id, (date(2026, 3, 1), date(2026, 3, 3)))
    await reserve(room_id, (date(2026, 3, 5), date(2026, 3, 7)))

    response = await client.patch(
        room_url(room_id), json={"is_active": False}, headers=manager_headers
    )

    assert [r["folio"] for r in response.json()["details"]["reservations"]] == ["R-0001", "R-0002"]


# --- Moving a room (location or type) while it is held: the same 409 ---


@pytest.mark.parametrize("field", ["location_id", "room_type_id"])
async def test_moving_a_room_with_future_active_reservations_answers_the_same_409(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
    session_factory: SessionFactory,
    field: str,
):
    destination = (
        await create_location("Torre Norte")
        if field == "location_id"
        else await create_room_type("Suite")
    )
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    reservation_id = await reserve(room_id, FUTURE, "confirmed", folio="R-0007")

    response = await client.patch(
        room_url(room_id), json={field: destination}, headers=manager_headers
    )

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "room_has_active_reservations"
    assert (
        body["message"]
        == "No se puede cambiar la locación ni el tipo: tiene reservaciones futuras activas"
    )
    assert body["details"] == {"reservations": [{"id": reservation_id, "folio": "R-0007"}]}
    stored = await rows(
        session_factory, f"SELECT location_id, room_type_id FROM rooms WHERE id = {room_id}"
    )
    assert (stored[0]["location_id"], stored[0]["room_type_id"]) == (
        hotel.location_id,
        hotel.room_type_id,
    )


async def test_other_edits_of_a_held_room_are_allowed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    reserve,
):
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await reserve(room_id, FUTURE)

    response = await client.patch(
        room_url(room_id), json={"code": "101-A", "notes": "Nueva"}, headers=manager_headers
    )

    assert response.status_code == 200


async def test_a_room_without_reservations_can_be_moved(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
    create_room: CreateRoom,
    reserve,
):
    north = await create_location("Torre Norte")
    room_id = await create_room(hotel.location_id, hotel.room_type_id, "101")
    await reserve(room_id, PAST, "completed")

    response = await client.patch(
        room_url(room_id), json={"location_id": north}, headers=manager_headers
    )

    assert response.status_code == 200
    assert response.json()["location"] == {"id": north, "name": "Torre Norte"}
