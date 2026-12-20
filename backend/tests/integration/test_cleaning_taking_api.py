"""HU-26: GET /api/limpieza/pendientes, GET /api/limpieza/mis-tareas and POST /api/limpieza/tareas/{id}/tomar."""

import asyncio
from dataclasses import dataclass, field

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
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
from tests.integration.test_cleaning_assignment_api import (
    RecordingPublisher,
    add_task,
    rows,
)
from tests.unit.fakes import FakeClock

PENDING_URL = "/api/limpieza/pendientes"
MINE_URL = "/api/limpieza/mis-tareas"
Factory = async_sessionmaker[AsyncSession]


def take_url(task_id: int) -> str:
    return f"/api/limpieza/tareas/{task_id}/tomar"


@pytest.fixture
def publisher(app: FastAPI) -> RecordingPublisher:
    recording = RecordingPublisher()
    app.dependency_overrides[dependencies.get_realtime_event_publisher] = lambda: recording
    return recording


@dataclass
class Hotel:
    """Mari and Lupe clean Centro and Nora Torre Norte (the database requires a location for cleaning staff)."""

    centro: int = 0
    norte: int = 0
    room_type: int = 0
    users: dict[str, int] = field(default_factory=dict)


@pytest.fixture
async def hotel(
    create_location: CreateLocation, create_room_type: CreateRoomType, create_user: CreateUser
) -> Hotel:
    data = Hotel(
        centro=await create_location("Centro"),
        norte=await create_location("Torre Norte"),
        room_type=await create_room_type("Doble"),
    )
    for name, location in (
        ("Mari", data.centro),
        ("Lupe", data.centro),
        ("Nora", data.norte),
    ):
        data.users[name] = await create_user(
            email=f"{name.lower()}@hotel.mx",
            role=UserRole.HOUSEKEEPING,
            full_name=name,
            location_id=location,
        )
    return data


@pytest.fixture
async def mari(client: httpx.AsyncClient, hotel: Hotel) -> dict[str, str]:
    return bearer(await login(client, "mari@hotel.mx"))


@pytest.fixture
async def lupe(client: httpx.AsyncClient, hotel: Hotel) -> dict[str, str]:
    return bearer(await login(client, "lupe@hotel.mx"))


async def new_task(
    create_room: CreateRoom,
    session_factory: Factory,
    hotel_id: int,
    hotel: Hotel,
    code: str,
    *,
    location: int | None = None,
    status: str = "pending",
    **kwargs,
) -> int:
    room_id = await create_room(location or hotel.centro, hotel.room_type, code, status="dirty")
    return await add_task(session_factory, hotel_id, room_id, status, **kwargs)


# --- Pending ---


async def test_pending_shows_only_the_pending_tasks_of_the_location_oldest_first(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    def make(code: str, **kwargs):
        return new_task(create_room, session_factory, hotel_id, hotel, code, **kwargs)

    newer = await make("102", created_at="2026-01-01 07:30+00")
    older = await make("101", created_at="2026-01-01 06:00+00")
    await make("103", status="assigned", assigned_to=hotel.users["Lupe"])
    await make("104", status="in_progress", assigned_to=hotel.users["Lupe"])
    await make("201", location=hotel.norte)

    response = await client.get(PENDING_URL, headers=mari)

    assert response.status_code == 200, response.text
    assert [card["id"] for card in response.json()] == [older, newer]
    first = response.json()[0]
    assert first["room"]["code"] == "101"
    assert first["room"]["location_name"] == "Centro"
    assert first["status"] == "pending"
    assert first["assignee"] is None


# --- My tasks ---


async def test_my_tasks_has_what_i_have_assigned_or_started_and_what_i_finished_today(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    me, other = hotel.users["Mari"], hotel.users["Lupe"]

    def make(code: str, status: str, owner: int, **kwargs):
        return new_task(
            create_room, session_factory, hotel_id, hotel, code, status=status,
            assigned_to=owner, **kwargs,
        )  # fmt: skip

    assigned = await make("101", "assigned", me, created_at="2026-01-01 05:00+00")
    started = await make("102", "in_progress", me, started_at="2026-01-01 07:00+00")
    done_today = await make(
        "103", "done", me, started_at="2026-01-01 06:30+00", finished_at="2026-01-01 07:00+00"
    )
    await make(
        "104", "done", me, started_at="2025-12-30 10:00+00", finished_at="2025-12-30 11:00+00"
    )
    await make("105", "assigned", other)
    await new_task(create_room, session_factory, hotel_id, hotel, "106")

    response = await client.get(MINE_URL, headers=mari)

    assert response.status_code == 200, response.text
    assert {card["id"] for card in response.json()} == {assigned, started, done_today}
    assert all(card["assignee"]["id"] == me for card in response.json())


# --- Taking ---


async def test_taking_a_task_assigns_it_to_me_without_who_assigned_and_records_everything(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    clock: FakeClock,
):
    task_id = await new_task(create_room, session_factory, hotel_id, hotel, "101")

    response = await client.post(take_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["status"]) == (task_id, "assigned")
    assert body["assignee"] == {"id": hotel.users["Mari"], "full_name": "Mari"}
    assert body["assigned_by"] is None
    assert body["assigned_at"] == "2026-01-01T08:00:00Z"
    assert await rows(
        session_factory,
        "SELECT status::text, assigned_to, assigned_by, assigned_at FROM cleaning_tasks",
    ) == [("assigned", hotel.users["Mari"], None, clock.now())]
    [published] = publisher.events
    assert published.name.value == "cleaning_task.changed"
    assert (published.entity_id, published.status, published.location_ids) == (
        task_id,
        "assigned",
        (hotel.centro,),
    )
    assert await rows(
        session_factory,
        "SELECT action, entity_id, user_id, new_values->>'assigned_to', new_values->>'assigned_by' "
        "FROM audit_logs WHERE entity_type = 'cleaning_task'",
    ) == [("cleaning_task_taken", task_id, hotel.users["Mari"], str(hotel.users["Mari"]), None)]
    # It is gone from the list of pending tasks and shows in «Mis tareas».
    assert (await client.get(PENDING_URL, headers=mari)).json() == []
    assert [card["id"] for card in (await client.get(MINE_URL, headers=mari)).json()] == [task_id]


async def test_a_task_somebody_took_first_is_409_task_taken_and_stays_with_them(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    lupe: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    task_id = await new_task(create_room, session_factory, hotel_id, hotel, "101")
    assert (await client.post(take_url(task_id), headers=lupe)).status_code == 200
    publisher.events.clear()

    response = await client.post(take_url(task_id), headers=mari)

    assert response.status_code == 409
    assert response.json()["code"] == "task_taken"
    assert "Otra persona ya tomó esta habitación" in response.json()["message"]
    assert await rows(session_factory, "SELECT assigned_to FROM cleaning_tasks") == [
        (hotel.users["Lupe"],)
    ]
    assert publisher.events == []
    assert (
        len(
            await rows(
                session_factory, "SELECT 1 FROM audit_logs WHERE action = 'cleaning_task_taken'"
            )
        )
        == 1
    )


@pytest.mark.parametrize("status", ["assigned", "in_progress", "done", "cancelled"])
async def test_a_task_reception_assigned_or_that_is_over_is_409_task_taken(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    status: str,
):
    owner = None if status == "cancelled" else hotel.users["Lupe"]
    task_id = await new_task(
        create_room, session_factory, hotel_id, hotel, "101", status=status, assigned_to=owner,
        started_at="2026-01-01 06:00+00" if status in ("in_progress", "done") else None,
        finished_at="2026-01-01 07:00+00" if status == "done" else None,
    )  # fmt: skip

    response = await client.post(take_url(task_id), headers=mari)

    assert (response.status_code, response.json()["code"]) == (409, "task_taken")
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [(status,)]


async def test_a_task_of_another_location_or_that_does_not_exist_is_404(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    other_location = await new_task(
        create_room, session_factory, hotel_id, hotel, "201", location=hotel.norte
    )

    foreign = await client.post(take_url(other_location), headers=mari)
    missing = await client.post(take_url(999999), headers=mari)

    assert (foreign.status_code, missing.status_code) == (404, 404)
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [("pending",)]
    assert publisher.events == []


async def test_two_employees_taking_the_same_task_at_once_one_wins_and_the_other_gets_409(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    lupe: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    task_id = await new_task(create_room, session_factory, hotel_id, hotel, "101")

    first, second = await asyncio.gather(
        client.post(take_url(task_id), headers=mari), client.post(take_url(task_id), headers=lupe)
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    winner_id = hotel.users["Mari"] if first.status_code == 200 else hotel.users["Lupe"]
    assert loser.json()["code"] == "task_taken"
    assert await rows(session_factory, "SELECT assigned_to, assigned_by FROM cleaning_tasks") == [
        (winner_id, None)
    ]
    assert (
        len(
            await rows(
                session_factory, "SELECT 1 FROM audit_logs WHERE action = 'cleaning_task_taken'"
            )
        )
        == 1
    )


async def test_a_task_assigned_by_reception_while_the_employee_taps_wins_over_the_take(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    task_id = await new_task(create_room, session_factory, hotel_id, hotel, "101")
    assigned = await client.post(
        f"/api/limpieza/tareas/{task_id}/asignar",
        json={"user_id": hotel.users["Lupe"]},
        headers=manager_headers,
    )
    assert assigned.status_code == 200

    response = await client.post(take_url(task_id), headers=mari)

    assert (response.status_code, response.json()["code"]) == (409, "task_taken")


# --- Who may use it ---


async def test_the_front_desk_cannot_use_these_endpoints_and_without_a_session_it_is_401(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_user: CreateUser,
):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    receptionist = bearer(await login(client, "rosa@hotel.mx"))
    forbidden = {
        "code": "forbidden",
        "message": "No tienes permiso para realizar esta acción",
        "details": None,
    }

    for headers in (manager_headers, receptionist):
        responses = [
            await client.get(PENDING_URL, headers=headers),
            await client.get(MINE_URL, headers=headers),
            await client.post(take_url(1), headers=headers),
        ]
        assert [r.status_code for r in responses] == [403, 403, 403]
        assert [r.json() for r in responses] == [forbidden] * 3
    anonymous = [
        await client.get(PENDING_URL),
        await client.get(MINE_URL),
        await client.post(take_url(1)),
    ]
    assert [r.status_code for r in anonymous] == [401, 401, 401]


async def test_a_hotel_never_sees_nor_takes_the_tasks_of_another(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: Factory,
    create_room_type: CreateRoomType,
):
    hotel_a, hotel_b = two_hotels.a, two_hotels.b
    room_type_b = await create_room_type("Doble", hotel=hotel_b.hotel_id)
    async with session_factory() as session, session.begin():
        room_id = (
            await session.execute(
                text(
                    "INSERT INTO rooms (hotel_id, location_id, room_type_id, code, is_active, status) "
                    "VALUES (:hotel_id, :location_id, :room_type_id, '101', true, 'dirty') RETURNING id"
                ),
                {
                    "hotel_id": hotel_b.hotel_id,
                    "location_id": hotel_b.location_id,
                    "room_type_id": room_type_b,
                },
            )
        ).scalar_one()
    task_b = await add_task(session_factory, hotel_b.hotel_id, room_id)
    maid_a = bearer_header(hotel_a.users[UserRole.HOUSEKEEPING].token)
    maid_b = bearer_header(hotel_b.users[UserRole.HOUSEKEEPING].token)

    assert (await client.get(PENDING_URL, headers=maid_a)).json() == []
    assert (await client.post(take_url(task_b), headers=maid_a)).status_code == 404
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [("pending",)]
    own = await client.get(PENDING_URL, headers=maid_b)
    assert [card["id"] for card in own.json()] == [task_b]
