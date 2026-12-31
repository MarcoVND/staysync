"""HU-25: GET /api/limpieza/tareas, GET /api/limpieza/personal and POST /api/limpieza/tareas/{id}/asignar."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.domain.cleaning import StaffNotification
from backend.domain.ports import PushNotifier, RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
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

TASKS_URL = "/api/limpieza/tareas"
STAFF_URL = "/api/limpieza/personal"
Factory = async_sessionmaker[AsyncSession]
# The fake clock is 2026-01-01 08:00 UTC = 02:00 of the 1st in Mexico City (UTC-6): the day of the hotel
# starts at 06:00 UTC.
LOCAL_DAY_START = datetime(2026, 1, 1, 6, 0, tzinfo=UTC)


class RecordingPublisher(RealtimeEventPublisher):
    def __init__(self) -> None:
        self.events: list[RealtimeEvent] = []

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        self.events.extend(events)


class RecordingPush(PushNotifier):
    def __init__(self) -> None:
        self.sent: list[StaffNotification] = []

    async def send(self, notification: StaffNotification) -> None:
        self.sent.append(notification)


@pytest.fixture
def publisher(app: FastAPI) -> RecordingPublisher:
    recording = RecordingPublisher()
    app.dependency_overrides[dependencies.get_realtime_event_publisher] = lambda: recording
    return recording


@pytest.fixture
def push(app: FastAPI) -> RecordingPush:
    recording = RecordingPush()
    app.dependency_overrides[dependencies.get_push_notifier] = lambda: recording
    return recording


@dataclass
class Hotel:
    """Two locations; maids Mari and Lupe in Centro, Nora in Torre Norte, Ines inactive in Centro."""

    centro: int = 0
    norte: int = 0
    room_type: int = 0
    maids: dict[str, int] = field(default_factory=dict)


@pytest.fixture
async def hotel(
    create_location: CreateLocation, create_room_type: CreateRoomType, create_user: CreateUser
) -> Hotel:
    data = Hotel(
        centro=await create_location("Centro"),
        norte=await create_location("Torre Norte"),
        room_type=await create_room_type("Doble"),
    )
    for name, location, active in (
        ("Mari", data.centro, True),
        ("Lupe", data.centro, True),
        ("Nora", data.norte, True),
        ("Ines", data.centro, False),
    ):
        data.maids[name] = await create_user(
            email=f"{name.lower()}@hotel.mx",
            role=UserRole.HOUSEKEEPING,
            full_name=name,
            location_id=location,
            is_active=active,
        )
    return data


@pytest.fixture
async def receptionist_headers(create_user: CreateUser, client: httpx.AsyncClient):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    return bearer(await login(client, "rosa@hotel.mx"))


async def add_task(
    session_factory: Factory,
    hotel_id: int,
    room_id: int,
    status: str = "pending",
    *,
    assigned_to: int | None = None,
    assigned_by: int | None = None,
    created_at: str = "2026-01-01 07:00+00",
    started_at: str | None = None,
    finished_at: str | None = None,
) -> int:
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO cleaning_tasks (hotel_id, room_id, status, assigned_to, assigned_by, "
                    "assigned_at, created_at, started_at, finished_at) VALUES (:hotel_id, :room_id, "
                    "CAST(:status AS cleaning_task_status), :assigned_to, :assigned_by, "
                    "CASE WHEN CAST(:assigned_to AS bigint) IS NULL THEN NULL ELSE CAST(:created_at AS timestamptz) END, "
                    "CAST(:created_at AS timestamptz), CAST(:started_at AS timestamptz), "
                    "CAST(:finished_at AS timestamptz)) RETURNING id"
                ),
                {
                    "hotel_id": hotel_id,
                    "room_id": room_id,
                    "status": status,
                    "assigned_to": assigned_to,
                    "assigned_by": assigned_by,
                    "created_at": datetime.fromisoformat(created_at),
                    "started_at": datetime.fromisoformat(started_at) if started_at else None,
                    "finished_at": datetime.fromisoformat(finished_at) if finished_at else None,
                },
            )
        ).scalar_one()


async def rows(session_factory: Factory, sql: str) -> list[tuple]:
    async with session_factory() as session:
        return [tuple(row) for row in (await session.execute(text(sql))).all()]


def assign_url(task_id: int) -> str:
    return f"{TASKS_URL}/{task_id}/asignar"


@pytest.fixture
async def pending_task(
    create_room: CreateRoom, session_factory: Factory, hotel: Hotel, hotel_id: int
) -> int:
    room_id = await create_room(hotel.centro, hotel.room_type, "101", status="dirty")
    return await add_task(session_factory, hotel_id, room_id)


# --- The list ---


async def test_the_list_has_the_open_tasks_and_the_ones_finished_today_with_what_the_cards_need(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    codes = {}
    for code, location in (("101", hotel.centro), ("102", hotel.centro), ("103", hotel.centro)):
        codes[code] = await create_room(location, hotel.room_type, code, status="dirty")
    codes["201"] = await create_room(hotel.norte, hotel.room_type, "201", status="dirty")
    manager_id = (
        await rows(session_factory, "SELECT id FROM users WHERE email = 'gerente@hotel.mx'")
    )[0][0]
    mari = hotel.maids["Mari"]
    pending = await add_task(session_factory, hotel_id, codes["101"])
    assigned = await add_task(
        session_factory,
        hotel_id,
        codes["102"],
        "assigned",
        assigned_to=mari,
        assigned_by=manager_id,
    )
    taken = await add_task(
        session_factory, hotel_id, codes["103"], "in_progress", assigned_to=mari,
        started_at="2026-01-01 07:30+00",
    )  # fmt: skip
    done = await add_task(
        session_factory, hotel_id, codes["201"], "done", assigned_to=hotel.maids["Nora"],
        assigned_by=manager_id, started_at="2026-01-01 06:30+00", finished_at="2026-01-01 07:15+00",
    )  # fmt: skip

    response = await client.get(TASKS_URL, headers=manager_headers)

    assert response.status_code == 200, response.text
    cards = {card["id"]: card for card in response.json()}
    assert set(cards) == {pending, assigned, taken, done}
    assert cards[pending]["room"] == {
        "id": codes["101"],
        "code": "101",
        "location_id": hotel.centro,
        "location_name": "Centro",
    }
    assert cards[pending]["created_at"] == "2026-01-01T07:00:00Z"
    assert (
        cards[pending]["status"],
        cards[pending]["assignee"],
        cards[pending]["assigned_by"],
    ) == (
        "pending",
        None,
        None,
    )
    assert cards[assigned]["assignee"] == {"id": mari, "full_name": "Mari"}
    assert cards[assigned]["assigned_by"] == {"id": manager_id, "full_name": "Gerente Uno"}
    # Taken by the employee: a responsible and nobody who assigned.
    assert cards[taken]["assignee"]["full_name"] == "Mari"
    assert cards[taken]["assigned_by"] is None
    assert cards[taken]["started_at"] == "2026-01-01T07:30:00Z"
    assert cards[done]["finished_at"] == "2026-01-01T07:15:00Z"
    assert cards[done]["room"]["location_name"] == "Torre Norte"


async def test_finished_today_uses_the_day_of_the_hotel_not_utc_and_cancelled_never_shows(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    maid = hotel.maids["Mari"]
    ids = {}
    # 05:30 UTC of the 1st is still 23:30 of Dec 31 at the hotel: yesterday, though its UTC date is today.
    for code, status, finished in (
        ("101", "done", "2026-01-01 05:30+00"),
        ("102", "done", "2026-01-01 06:00+00"),
        ("103", "done", "2026-01-01 07:59+00"),
        ("104", "cancelled", None),
    ):
        room_id = await create_room(hotel.centro, hotel.room_type, code)
        ids[code] = await add_task(
            session_factory, hotel_id, room_id, status,
            assigned_to=maid if status == "done" else None, finished_at=finished,
            started_at="2025-12-31 20:00+00" if status == "done" else None,
        )  # fmt: skip

    response = await client.get(TASKS_URL, headers=manager_headers)

    assert {card["id"] for card in response.json()} == {ids["102"], ids["103"]}
    cancelled = await client.get(TASKS_URL, params={"status": "cancelled"}, headers=manager_headers)
    assert cancelled.json() == []


async def test_the_list_can_be_narrowed_by_location_and_status(
    client: httpx.AsyncClient,
    receptionist_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    centro_room = await create_room(hotel.centro, hotel.room_type, "101")
    norte_room = await create_room(hotel.norte, hotel.room_type, "201")
    other_centro = await create_room(hotel.centro, hotel.room_type, "102")
    pending = await add_task(session_factory, hotel_id, centro_room)
    norte = await add_task(session_factory, hotel_id, norte_room)
    assigned = await add_task(
        session_factory, hotel_id, other_centro, "assigned", assigned_to=hotel.maids["Mari"]
    )

    async def ids(**params: object) -> list[int]:
        response = await client.get(TASKS_URL, params=params, headers=receptionist_headers)
        assert response.status_code == 200, response.text
        return [card["id"] for card in response.json()]

    assert await ids(location_id=hotel.centro) == [pending, assigned]
    assert await ids(location_id=hotel.norte) == [norte]
    assert await ids(status="assigned") == [assigned]
    assert await ids(location_id=hotel.norte, status="assigned") == []


async def test_the_list_costs_the_same_queries_whatever_the_number_of_tasks(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    app_engine: AsyncEngine,
    create_room: CreateRoom,
    session_factory: Factory,
):
    statements: list[str] = []

    def count(_connection, _cursor, statement, *_args) -> None:  # noqa: ANN001
        statements.append(statement)

    event.listen(app_engine.sync_engine, "before_cursor_execute", count)
    try:
        await client.get(TASKS_URL, headers=manager_headers)
        small = len(statements)
        for number in range(25):
            room_id = await create_room(hotel.centro, hotel.room_type, f"3{number:02d}")
            await add_task(
                session_factory, hotel_id, room_id, "assigned", assigned_to=hotel.maids["Mari"],
                assigned_by=hotel.maids["Lupe"],
            )  # fmt: skip
        statements.clear()
        response = await client.get(TASKS_URL, headers=manager_headers)
        large = len(statements)
    finally:
        event.remove(app_engine.sync_engine, "before_cursor_execute", count)

    assert len(response.json()) == 25
    assert large == small


# --- The staff ---


async def test_only_the_active_housekeeping_staff_of_the_location_is_listed_with_their_open_tasks(
    client: httpx.AsyncClient,
    receptionist_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    create_user: CreateUser,
    session_factory: Factory,
):
    await create_user(
        email="recep2@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Recepcionista Centro"
    )
    mari = hotel.maids["Mari"]
    for code, status in (("101", "assigned"), ("102", "in_progress"), ("103", "done")):
        room_id = await create_room(hotel.centro, hotel.room_type, code)
        await add_task(
            session_factory, hotel_id, room_id, status, assigned_to=mari,
            started_at="2026-01-01 06:30+00" if status != "assigned" else None,
            finished_at="2026-01-01 07:00+00" if status == "done" else None,
        )  # fmt: skip

    centro = await client.get(
        STAFF_URL, params={"locacion": hotel.centro}, headers=receptionist_headers
    )
    norte = await client.get(
        STAFF_URL, params={"locacion": hotel.norte}, headers=receptionist_headers
    )

    assert centro.status_code == 200, centro.text
    # Sorted by name; Ines (inactive), Nora (other location) and the receptionist do not appear;
    # the finished task does not count as open.
    assert centro.json() == [
        {"id": hotel.maids["Lupe"], "full_name": "Lupe", "open_tasks": 0},
        {"id": mari, "full_name": "Mari", "open_tasks": 2},
    ]
    assert norte.json() == [{"id": hotel.maids["Nora"], "full_name": "Nora", "open_tasks": 0}]


async def test_the_staff_of_a_location_that_does_not_exist_is_404_and_the_location_is_required(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    unknown = await client.get(STAFF_URL, params={"locacion": 999999}, headers=manager_headers)
    missing = await client.get(STAFF_URL, headers=manager_headers)

    assert unknown.status_code == 404
    assert missing.status_code == 422


# --- Assigning and reassigning ---


async def test_assigning_a_pending_task_saves_who_and_when_notifies_and_publishes(
    client: httpx.AsyncClient,
    receptionist_headers: dict[str, str],
    hotel: Hotel,
    pending_task: int,
    publisher: RecordingPublisher,
    push: RecordingPush,
    session_factory: Factory,
    clock,
):
    mari = hotel.maids["Mari"]

    response = await client.post(
        assign_url(pending_task), json={"user_id": mari}, headers=receptionist_headers
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["status"]) == (pending_task, "assigned")
    assert body["assignee"] == {"id": mari, "full_name": "Mari"}
    assert body["assigned_by"]["full_name"] == "Rosa"
    assert body["assigned_at"] == "2026-01-01T08:00:00Z"
    stored = await rows(
        session_factory,
        "SELECT status::text, assigned_to, assigned_by IS NOT NULL, assigned_at FROM cleaning_tasks",
    )
    assert stored == [("assigned", mari, True, clock.now())]
    notices = await rows(
        session_factory,
        "SELECT user_id, type::text, title, body, room_id IS NOT NULL, cleaning_task_id, read_at, push_sent_at "
        "FROM staff_notifications",
    )
    assert notices == [
        (mari, "task_assigned", "Tarea asignada", "Limpiar la habitación 101 · Centro", True,
         pending_task, None, None)
    ]  # fmt: skip
    assert [n.user_id for n in push.sent] == [mari]
    published, personal = publisher.events
    assert published.name.value == "cleaning_task.changed"
    assert (published.entity_id, published.status, published.location_ids) == (
        pending_task,
        "assigned",
        (hotel.centro,),
    )
    assert (personal.name.value, personal.user_id) == ("notification.created", mari)
    audit = await rows(
        session_factory,
        "SELECT action, entity_type, entity_id, user_id IS NOT NULL, new_values->>'assigned_to' "
        "FROM audit_logs WHERE entity_type = 'cleaning_task'",
    )
    assert audit == [("cleaning_task_assigned", "cleaning_task", pending_task, True, str(mari))]


async def test_an_assigned_task_can_be_reassigned_to_another_employee_of_the_location(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    pending_task: int,
    session_factory: Factory,
):
    await client.post(
        assign_url(pending_task), json={"user_id": hotel.maids["Mari"]}, headers=manager_headers
    )

    response = await client.post(
        assign_url(pending_task), json={"user_id": hotel.maids["Lupe"]}, headers=manager_headers
    )

    assert response.status_code == 200, response.text
    assert response.json()["assignee"]["full_name"] == "Lupe"
    assert await rows(session_factory, "SELECT status::text, assigned_to FROM cleaning_tasks") == [
        ("assigned", hotel.maids["Lupe"])
    ]
    assert await rows(
        session_factory,
        "SELECT action FROM audit_logs WHERE entity_type = 'cleaning_task' ORDER BY id",
    ) == [("cleaning_task_assigned",), ("cleaning_task_reassigned",)]
    notified = await rows(session_factory, "SELECT user_id FROM staff_notifications ORDER BY id")
    assert notified == [(hotel.maids["Mari"],), (hotel.maids["Lupe"],)]


async def test_asking_again_for_the_same_employee_is_not_notified_twice(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    pending_task: int,
    publisher: RecordingPublisher,
    session_factory: Factory,
):
    body = {"user_id": hotel.maids["Mari"]}
    await client.post(assign_url(pending_task), json=body, headers=manager_headers)

    again = await client.post(assign_url(pending_task), json=body, headers=manager_headers)

    assert again.status_code == 200
    assert again.json()["assignee"]["full_name"] == "Mari"
    assert len(await rows(session_factory, "SELECT 1 FROM staff_notifications")) == 1
    assert [event.name.value for event in publisher.events] == [
        "cleaning_task.changed",
        "notification.created",
    ]


@pytest.mark.parametrize(
    ("employee", "fragment"),
    [
        ("Nora", "locación"),
        ("Ines", "inactivo"),
        ("rosa", "personal de limpieza"),
    ],
)
async def test_an_employee_that_cannot_clean_the_room_is_422_with_a_message_in_spanish(
    client: httpx.AsyncClient,
    receptionist_headers: dict[str, str],
    hotel: Hotel,
    pending_task: int,
    publisher: RecordingPublisher,
    session_factory: Factory,
    employee: str,
    fragment: str,
):
    if employee == "rosa":
        user_id = (
            await rows(session_factory, "SELECT id FROM users WHERE email = 'rosa@hotel.mx'")
        )[0][0]
    else:
        user_id = hotel.maids[employee]

    response = await client.post(
        assign_url(pending_task), json={"user_id": user_id}, headers=receptionist_headers
    )

    assert response.status_code == 422
    assert fragment in response.json()["details"]["user_id"][0]
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [("pending",)]
    assert await rows(session_factory, "SELECT 1 FROM staff_notifications") == []
    assert publisher.events == []


async def test_an_unknown_employee_is_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str], pending_task: int
):
    response = await client.post(
        assign_url(pending_task), json={"user_id": 999999}, headers=manager_headers
    )

    assert response.status_code == 422
    assert response.json()["details"]["user_id"] == ["El empleado no existe."]


@pytest.mark.parametrize(
    ("status", "fragment"),
    [
        ("in_progress", "ya se está limpiando"),
        ("done", "terminada"),
        ("cancelled", "cancelada"),
    ],
)
async def test_a_task_that_started_or_ended_is_409_and_stays_untouched(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    status: str,
    fragment: str,
):
    room_id = await create_room(hotel.centro, hotel.room_type, "101")
    mari = hotel.maids["Mari"]
    task_id = await add_task(
        session_factory, hotel_id, room_id, status,
        assigned_to=None if status == "cancelled" else mari,
        started_at="2026-01-01 06:30+00" if status in ("in_progress", "done") else None,
        finished_at="2026-01-01 07:00+00" if status == "done" else None,
    )  # fmt: skip

    response = await client.post(
        assign_url(task_id), json={"user_id": hotel.maids["Lupe"]}, headers=manager_headers
    )

    assert response.status_code == 409
    assert response.json()["code"] == "cleaning_task_not_assignable"
    assert fragment in response.json()["message"]
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [(status,)]
    assert await rows(session_factory, "SELECT 1 FROM staff_notifications") == []
    assert publisher.events == []


async def test_a_task_that_does_not_exist_is_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    response = await client.post(
        assign_url(999999), json={"user_id": hotel.maids["Mari"]}, headers=manager_headers
    )

    assert response.status_code == 404


async def test_two_simultaneous_assignments_leave_one_consistent_result(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    pending_task: int,
    session_factory: Factory,
):
    first, second = await asyncio.gather(
        client.post(
            assign_url(pending_task), json={"user_id": hotel.maids["Mari"]}, headers=manager_headers
        ),
        client.post(
            assign_url(pending_task), json={"user_id": hotel.maids["Lupe"]}, headers=manager_headers
        ),
    )

    # They go one after the other (row lock): the first assigns and the second reassigns.
    assert (first.status_code, second.status_code) == (200, 200)
    actions = await rows(
        session_factory,
        "SELECT action FROM audit_logs WHERE entity_type = 'cleaning_task' ORDER BY id",
    )
    assert actions == [("cleaning_task_assigned",), ("cleaning_task_reassigned",)]
    [(assigned_to,)] = await rows(session_factory, "SELECT assigned_to FROM cleaning_tasks")
    notified = await rows(session_factory, "SELECT user_id FROM staff_notifications ORDER BY id")
    assert assigned_to == notified[-1][0]
    assert len(notified) == 2


# --- Who may use it ---


async def test_the_cleaning_staff_cannot_use_any_of_the_endpoints(
    client: httpx.AsyncClient, hotel: Hotel, pending_task: int
):
    headers = bearer(await login(client, "mari@hotel.mx"))
    forbidden = {
        "code": "forbidden",
        "message": "No tienes permiso para realizar esta acción",
        "details": None,
    }

    listing = await client.get(TASKS_URL, headers=headers)
    staff = await client.get(STAFF_URL, params={"locacion": hotel.centro}, headers=headers)
    assign = await client.post(
        assign_url(pending_task), json={"user_id": hotel.maids["Mari"]}, headers=headers
    )

    assert [r.status_code for r in (listing, staff, assign)] == [403, 403, 403]
    assert [r.json() for r in (listing, staff, assign)] == [forbidden] * 3


async def test_without_a_session_every_endpoint_is_401(client: httpx.AsyncClient):
    responses = [
        await client.get(TASKS_URL),
        await client.get(STAFF_URL, params={"locacion": 1}),
        await client.post(assign_url(1), json={"user_id": 1}),
    ]

    assert [response.status_code for response in responses] == [401, 401, 401]


async def test_a_hotel_never_sees_nor_assigns_the_tasks_or_staff_of_another(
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
    manager_a = bearer_header(hotel_a.manager.token)
    maid_b = hotel_b.users[UserRole.HOUSEKEEPING].id
    maid_a = hotel_a.users[UserRole.HOUSEKEEPING].id

    listing = await client.get(TASKS_URL, headers=manager_a)
    staff_of_b = await client.get(
        STAFF_URL, params={"locacion": hotel_b.location_id}, headers=manager_a
    )
    assign = await client.post(assign_url(task_b), json={"user_id": maid_a}, headers=manager_a)
    assign_own_to_b = await client.post(
        assign_url(task_b), json={"user_id": maid_b}, headers=manager_a
    )

    assert listing.json() == []
    assert staff_of_b.status_code == 404
    assert (assign.status_code, assign_own_to_b.status_code) == (404, 404)
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [("pending",)]
    # Hotel B sees its own task.
    own = await client.get(TASKS_URL, headers=bearer_header(hotel_b.manager.token))
    assert [card["id"] for card in own.json()] == [task_b]
