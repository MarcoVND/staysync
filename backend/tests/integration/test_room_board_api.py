"""HU-24: GET /api/habitaciones/estado, the room status board of the front desk."""

from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    bearer,
    login,
)
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_daily_panel_api import insert_reservation

BOARD_URL = "/api/habitaciones/estado"
Factory = async_sessionmaker[AsyncSession]
# The fake clock is 2026-01-01 08:00 UTC: «today» of the hotel is 2026-01-01.
TODAY = date(2026, 1, 1)
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)


class Hotel:
    """Two locations with rooms 101 and 102 (Centro), 201 and 202 (Torre Norte), all «Disponible»."""

    def __init__(self) -> None:
        self.centro = 0
        self.norte = 0
        self.room_type = 0
        self.rooms: dict[str, int] = {}


@pytest.fixture
async def hotel(
    create_location: CreateLocation, create_room_type: CreateRoomType, create_room: CreateRoom
) -> Hotel:
    data = Hotel()
    data.centro, data.norte = await create_location("Centro"), await create_location("Torre Norte")
    data.room_type = await create_room_type("Doble")
    for code, location in (
        ("101", data.centro),
        ("102", data.centro),
        ("201", data.norte),
        ("202", data.norte),
    ):
        data.rooms[code] = await create_room(location, data.room_type, code)
    return data


async def set_status(session_factory: Factory, room_id: int, status: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE rooms SET status = CAST(:status AS room_status) WHERE id = :id"),
            {"status": status, "id": room_id},
        )


async def add_cleaning_task(
    session_factory: Factory,
    hotel_id: int,
    room_id: int,
    status: str,
    assigned_to: int | None = None,
) -> int:
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO cleaning_tasks (hotel_id, room_id, status, assigned_to) VALUES "
                    "(:hotel_id, :room_id, CAST(:status AS cleaning_task_status), :assigned_to) "
                    "RETURNING id"
                ),
                {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "status": status,
                    "assigned_to": assigned_to,
                },
            )
        ).scalar_one()


async def add_maintenance_report(
    session_factory: Factory,
    hotel_id: int,
    room_id: int,
    reported_by: int,
    description: str,
    *,
    status: str = "open",
    blocks_room: bool = False,
) -> int:
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO maintenance_reports (hotel_id, room_id, reported_by, description, "
                    "blocks_room, status, closed_at) VALUES (:hotel_id, :room_id, :reported_by, "
                    ":description, :blocks_room, CAST(:status AS maintenance_status), "
                    "CASE WHEN :status = 'closed' THEN now() END) RETURNING id"
                ),
                {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "reported_by": reported_by,
                    "description": description,
                    "blocks_room": blocks_room,
                    "status": status,
                },
            )
        ).scalar_one()


async def get_board(client: httpx.AsyncClient, headers: dict[str, str], **params) -> list[dict]:
    response = await client.get(BOARD_URL, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def by_code(board: list[dict]) -> dict[str, dict]:
    return {room["code"]: room for room in board}


@pytest.fixture
async def receptionist_headers(create_user: CreateUser, client: httpx.AsyncClient):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    return bearer(await login(client, "rosa@hotel.mx"))


# --- The content of each card ---


async def test_every_active_room_comes_with_its_type_location_and_status_sorted_by_location_and_code(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: Factory,
):
    await create_room(hotel.centro, hotel.room_type, "9")
    await create_room(hotel.centro, hotel.room_type, "103", is_active=False)
    await set_status(session_factory, hotel.rooms["202"], "cleaning")

    board = await get_board(client, manager_headers)

    assert [(room["location"]["name"], room["code"]) for room in board] == [
        ("Centro", "9"),
        ("Centro", "101"),
        ("Centro", "102"),
        ("Torre Norte", "201"),
        ("Torre Norte", "202"),
    ]
    first = by_code(board)["101"]
    assert first == {
        "id": hotel.rooms["101"],
        "code": "101",
        "room_type": {"id": hotel.room_type, "name": "Doble"},
        "location": {"id": hotel.centro, "name": "Centro"},
        "status": "available",
        "current_guest": None,
        "next_arrival": None,
        "cleaning_task": None,
        "open_maintenance_reports": {"count": 0, "items": []},
    }
    assert by_code(board)["202"]["status"] == "cleaning"


async def test_an_occupied_room_shows_the_guest_that_is_in_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
    hotel_id: int,
):
    reservation_id = await insert_reservation(
        session_factory,
        hotel_id,
        hotel.rooms["101"],
        status="in_house",
        check_in=YESTERDAY,
        check_out=TOMORROW,
        folio="R-ADENTRO",
        guest_name="Ana Adentro",
    )
    await set_status(session_factory, hotel.rooms["101"], "occupied")
    # A later reservation of the same room must not replace the guest in it.
    await insert_reservation(
        session_factory,
        hotel_id,
        hotel.rooms["101"],
        status="confirmed",
        check_in=TOMORROW,
        check_out=TOMORROW + timedelta(days=2),
        folio="R-SIGUE",
    )

    room = by_code(await get_board(client, manager_headers))["101"]

    assert room["status"] == "occupied"
    assert room["current_guest"] == {
        "name": "Ana Adentro",
        "reservation_id": reservation_id,
        "folio": "R-ADENTRO",
        "check_in_date": "2025-12-31",
        "check_out_date": "2026-01-02",
    }
    assert room["next_arrival"] is None


async def test_an_available_room_shows_the_next_confirmed_arrival_only(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
    hotel_id: int,
):
    room_id = hotel.rooms["101"]
    stay = (TOMORROW + timedelta(days=3), TOMORROW + timedelta(days=5))

    async def book(folio: str, status: str, check_in: date, check_out: date, **fields) -> int:
        return await insert_reservation(
            session_factory,
            hotel_id,
            room_id,
            status=status,
            check_in=check_in,
            check_out=check_out,
            folio=folio,
            **fields,
        )

    await book("R-PASADA", "completed", YESTERDAY - timedelta(days=4), YESTERDAY)
    await book(
        "R-CANCELADA", "cancelled", TOMORROW + timedelta(days=1), TOMORROW + timedelta(days=2)
    )
    await book("R-APARTADO", "pending_deposit", TOMORROW, TOMORROW + timedelta(days=1))
    await book("R-LEJANA", "confirmed", TOMORROW + timedelta(days=9), TOMORROW + timedelta(days=10))
    next_id = await book("R-PROXIMA", "confirmed", *stay, guest_name="Beto Próximo")

    room = by_code(await get_board(client, manager_headers))["101"]

    assert room["current_guest"] is None
    assert room["next_arrival"] == {
        "reservation_id": next_id,
        "folio": "R-PROXIMA",
        "guest_name": "Beto Próximo",
        "check_in_date": stay[0].isoformat(),
        "check_out_date": stay[1].isoformat(),
    }


async def test_a_released_reservation_and_a_late_confirmed_one_for_the_next_arrival(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
    hotel_id: int,
):
    released = await insert_reservation(
        session_factory,
        hotel_id,
        hotel.rooms["101"],
        status="confirmed",
        check_in=TOMORROW,
        check_out=TOMORROW + timedelta(days=1),
        folio="R-LIBERADA",
    )
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservation_rooms SET released_at = now() WHERE reservation_id = :id"),
            {"id": released},
        )
    # Confirmed, should have arrived yesterday and still has nights left: it is the one waiting.
    late = await insert_reservation(
        session_factory,
        hotel_id,
        hotel.rooms["102"],
        status="confirmed",
        check_in=YESTERDAY,
        check_out=TOMORROW,
        folio="R-ATRASADA",
    )
    # Confirmed but its stay is over: nobody is coming.
    await insert_reservation(
        session_factory,
        hotel_id,
        hotel.rooms["201"],
        status="confirmed",
        check_in=YESTERDAY - timedelta(days=3),
        check_out=TODAY,
        folio="R-VIEJA",
    )

    board = by_code(await get_board(client, manager_headers))

    assert board["101"]["next_arrival"] is None
    assert board["102"]["next_arrival"]["reservation_id"] == late
    assert board["201"]["next_arrival"] is None


async def test_a_dirty_room_shows_its_open_cleaning_task_and_who_is_responsible(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_user: CreateUser,
    session_factory: Factory,
    hotel_id: int,
):
    maid_id = await create_user(
        email="mari@hotel.mx",
        role=UserRole.HOUSEKEEPING,
        full_name="Mari",
        location_id=hotel.centro,
    )
    for code in ("101", "102", "201"):
        await set_status(session_factory, hotel.rooms[code], "dirty")
    task_id = await add_cleaning_task(
        session_factory, hotel_id, hotel.rooms["101"], "assigned", assigned_to=maid_id
    )
    pending_id = await add_cleaning_task(session_factory, hotel_id, hotel.rooms["102"], "pending")
    # A finished task is history: it is not shown.
    await add_cleaning_task(
        session_factory, hotel_id, hotel.rooms["201"], "done", assigned_to=maid_id
    )

    board = by_code(await get_board(client, manager_headers))

    assert board["101"]["cleaning_task"] == {
        "id": task_id,
        "status": "assigned",
        "assignee": {"id": maid_id, "full_name": "Mari"},
    }
    assert board["102"]["cleaning_task"] == {
        "id": pending_id,
        "status": "pending",
        "assignee": None,
    }
    assert board["201"]["cleaning_task"] is None


async def test_an_out_of_service_room_shows_its_open_maintenance_reports(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_user: CreateUser,
    session_factory: Factory,
    hotel_id: int,
):
    reporter = await create_user(
        email="mari@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=hotel.centro
    )
    room_id = hotel.rooms["101"]
    await set_status(session_factory, room_id, "out_of_service")
    await add_maintenance_report(
        session_factory, hotel_id, room_id, reporter, "Regadera rota", blocks_room=True
    )
    await add_maintenance_report(
        session_factory, hotel_id, room_id, reporter, "Foco fundido", status="in_progress"
    )
    await add_maintenance_report(
        session_factory, hotel_id, room_id, reporter, "Ya resuelta", status="closed"
    )

    room = by_code(await get_board(client, manager_headers))["101"]

    reports = room["open_maintenance_reports"]
    assert reports["count"] == 2
    # The latest first.
    assert [
        (item["description"], item["status"], item["blocks_room"]) for item in reports["items"]
    ] == [
        ("Foco fundido", "in_progress", False),
        ("Regadera rota", "open", True),
    ]
    assert {"id", "created_at"} <= set(reports["items"][0])


async def test_the_list_of_maintenance_reports_is_short_but_the_count_is_complete(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_user: CreateUser,
    session_factory: Factory,
    hotel_id: int,
):
    reporter = await create_user(
        email="mari@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=hotel.centro
    )
    for number in range(5):
        await add_maintenance_report(
            session_factory, hotel_id, hotel.rooms["101"], reporter, f"Falla {number}"
        )
    await add_maintenance_report(session_factory, hotel_id, hotel.rooms["102"], reporter, "Otra")

    board = by_code(await get_board(client, manager_headers))

    assert board["101"]["open_maintenance_reports"]["count"] == 5
    assert [item["description"] for item in board["101"]["open_maintenance_reports"]["items"]] == [
        "Falla 4",
        "Falla 3",
        "Falla 2",
    ]
    assert board["102"]["open_maintenance_reports"]["count"] == 1


# --- Filters ---


async def test_the_filters_narrow_by_location_and_by_status(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
):
    await set_status(session_factory, hotel.rooms["101"], "dirty")
    await set_status(session_factory, hotel.rooms["201"], "dirty")
    await set_status(session_factory, hotel.rooms["202"], "occupied")

    in_centro = await get_board(client, manager_headers, location_id=hotel.centro)
    dirty = await get_board(client, manager_headers, status="dirty")
    dirty_in_norte = await get_board(
        client, manager_headers, status="dirty", location_id=hotel.norte
    )
    none_found = await get_board(client, manager_headers, status="out_of_service")

    assert [room["code"] for room in in_centro] == ["101", "102"]
    assert [room["code"] for room in dirty] == ["101", "201"]
    assert [room["code"] for room in dirty_in_norte] == ["201"]
    assert none_found == []


async def test_an_unknown_status_is_a_validation_error(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.get(BOARD_URL, params={"status": "sleeping"}, headers=manager_headers)

    assert response.status_code == 422


# --- Permissions ---


async def test_the_receptionist_sees_every_location(
    client: httpx.AsyncClient, receptionist_headers: dict[str, str], hotel: Hotel
):
    board = await get_board(client, receptionist_headers)

    assert len(board) == 4


async def test_the_session_is_required(client: httpx.AsyncClient):
    response = await client.get(BOARD_URL)

    assert response.status_code == 401


async def test_the_cleaning_staff_only_sees_the_rooms_of_their_location(
    client: httpx.AsyncClient, create_user: CreateUser, hotel: Hotel
):
    await create_user(email="mari@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=hotel.norte)
    headers = bearer(await login(client, "mari@hotel.mx"))

    everything = await get_board(client, headers)
    own = await get_board(client, headers, location_id=hotel.norte)
    other = await get_board(client, headers, location_id=hotel.centro)
    dirty = await get_board(client, headers, status="dirty")

    assert [room["code"] for room in everything] == ["201", "202"]
    assert [room["code"] for room in own] == ["201", "202"]
    assert other == []
    assert dirty == []


# --- Hotel isolation ---


async def test_a_hotel_never_sees_the_rooms_of_another(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    create_user: CreateUser,
    session_factory: Factory,
):
    hotel_a, hotel_b = two_hotels.a, two_hotels.b
    type_a = await create_room_type("Doble", hotel=hotel_a.hotel_id)
    type_b = await create_room_type("Doble", hotel=hotel_b.hotel_id)
    room_a = await create_room(hotel_a.location_id, type_a, "A-1", hotel=hotel_a.hotel_id)
    room_b = await create_room(
        hotel_b.location_id, type_b, "B-1", hotel=hotel_b.hotel_id, status="dirty"
    )
    maid_b = hotel_b.users[UserRole.HOUSEKEEPING].id
    await add_cleaning_task(session_factory, hotel_b.hotel_id, room_b, "assigned", maid_b)
    await insert_reservation(
        session_factory,
        hotel_b.hotel_id,
        room_b,
        status="confirmed",
        check_in=TOMORROW,
        check_out=TOMORROW + timedelta(days=1),
        folio="R-OTRO",
        guest_name="Huésped de Beta",
    )

    response_a = await client.get(BOARD_URL, headers=bearer_header(hotel_a.manager.token))
    response_b = await client.get(BOARD_URL, headers=bearer_header(hotel_b.manager.token))
    asking_for_b = await client.get(
        BOARD_URL,
        params={"location_id": hotel_b.location_id},
        headers=bearer_header(hotel_a.manager.token),
    )

    assert [room["id"] for room in response_a.json()] == [room_a]
    assert [room["id"] for room in response_b.json()] == [room_b]
    assert asking_for_b.json() == []
    for leaked in ("Huésped de Beta", "R-OTRO", hotel_b.location_name, "B-1"):
        assert leaked not in response_a.text
    assert response_b.json()[0]["cleaning_task"]["assignee"]["id"] == maid_b


# --- Efficiency ---


async def test_the_number_of_queries_does_not_depend_on_the_number_of_rooms(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    app_engine: AsyncEngine,
    create_room: CreateRoom,
    create_user: CreateUser,
    session_factory: Factory,
    hotel_id: int,
):
    statements: list[str] = []

    def count(_connection, _cursor, statement, *_args) -> None:  # noqa: ANN001
        statements.append(statement)

    event.listen(app_engine.sync_engine, "before_cursor_execute", count)
    try:
        await get_board(client, manager_headers)
        small = len(statements)

        maid_id = await create_user(
            email="mari@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=hotel.centro
        )
        for number in range(30):
            room_id = await create_room(
                hotel.norte, hotel.room_type, f"3{number:02d}", status="dirty"
            )
            await add_cleaning_task(session_factory, hotel_id, room_id, "assigned", maid_id)
            await add_maintenance_report(session_factory, hotel_id, room_id, maid_id, "Falla")
            await insert_reservation(
                session_factory,
                hotel_id,
                room_id,
                status="confirmed",
                check_in=TOMORROW,
                check_out=TOMORROW + timedelta(days=1),
                folio=f"R-{number:03d}",
            )
        statements.clear()
        board = await get_board(client, manager_headers)
        large = len(statements)
    finally:
        event.remove(app_engine.sync_engine, "before_cursor_execute", count)

    assert len(board) == 34
    assert large == small
