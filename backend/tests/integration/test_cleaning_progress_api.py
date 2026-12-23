"""HU-27: POST /api/limpieza/tareas/{id}/iniciar, POST .../terminar and GET /api/limpieza/mis-tareas/{id}."""

import asyncio

import httpx
import pytest
from sqlalchemy import text

from backend.domain.users import UserRole
from tests.integration.conftest import CreateRoom, CreateUser, bearer, login
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_cleaning_assignment_api import RecordingPublisher, add_task, rows
from tests.integration.test_cleaning_taking_api import Factory, Hotel, new_task
from tests.integration.test_cleaning_taking_api import hotel as hotel  # the fixtures of HU-26
from tests.integration.test_cleaning_taking_api import mari as mari
from tests.integration.test_cleaning_taking_api import publisher as publisher
from tests.integration.test_room_board_api import add_maintenance_report
from tests.unit.fakes import FakeClock


def start_url(task_id: int) -> str:
    return f"/api/limpieza/tareas/{task_id}/iniciar"


def finish_url(task_id: int) -> str:
    return f"/api/limpieza/tareas/{task_id}/terminar"


def detail_url(task_id: int) -> str:
    return f"/api/limpieza/mis-tareas/{task_id}"


async def room_status(session_factory: Factory) -> str:
    return (await rows(session_factory, "SELECT status::text FROM rooms"))[0][0]


async def assigned_task(
    create_room: CreateRoom,
    session_factory: Factory,
    hotel_id: int,
    hotel: Hotel,
    status: str = "assigned",
    owner: str = "Mari",
    code: str = "101",
) -> int:
    return await new_task(
        create_room, session_factory, hotel_id, hotel, code, status=status,
        assigned_to=hotel.users[owner],
        started_at="2026-01-01 07:00+00" if status == "in_progress" else None,
    )  # fmt: skip


# --- Start ---


async def test_starting_puts_the_task_in_progress_and_the_room_in_cleaning_with_the_hour(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    clock: FakeClock,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel)

    response = await client.post(start_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["room_status"]) == ("in_progress", "cleaning")
    assert body["started_at"] == "2026-01-01T08:00:00Z"
    assert body["finished_at"] is None
    assert await rows(
        session_factory, "SELECT status::text, started_at, finished_at FROM cleaning_tasks"
    ) == [("in_progress", clock.now(), None)]
    assert await room_status(session_factory) == "cleaning"
    room_event, task_event = publisher.events
    assert (room_event.name.value, room_event.status, room_event.location_ids) == (
        "room.status_changed",
        "cleaning",
        (hotel.centro,),
    )
    assert (task_event.name.value, task_event.entity_id, task_event.status) == (
        "cleaning_task.changed",
        task_id,
        "in_progress",
    )
    assert task_event.location_ids == (hotel.centro,)
    assert await rows(
        session_factory,
        "SELECT action, entity_id, user_id, old_values->>'room_status', new_values->>'room_status' "
        "FROM audit_logs WHERE entity_type = 'cleaning_task'",
    ) == [("cleaning_task_started", task_id, hotel.users["Mari"], "dirty", "cleaning")]


@pytest.mark.parametrize("status", ["pending", "in_progress", "done", "cancelled"])
async def test_starting_from_any_status_but_assigned_is_409_and_changes_nothing(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    status: str,
):
    task_id = await new_task(
        create_room, session_factory, hotel_id, hotel, "101", status=status,
        assigned_to=None if status == "pending" else hotel.users["Mari"],
        started_at="2026-01-01 06:00+00" if status in ("in_progress", "done") else None,
        finished_at="2026-01-01 07:00+00" if status == "done" else None,
    )  # fmt: skip
    # A task nobody has is not mine: 404, like any task of somebody else.
    expected = 404 if status == "pending" else 409

    response = await client.post(start_url(task_id), headers=mari)

    assert response.status_code == expected
    if expected == 409:
        assert response.json()["code"] == "cleaning_task_invalid_transition"
        assert response.json()["message"].endswith(".")
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [(status,)]
    assert await room_status(session_factory) == "dirty"
    assert publisher.events == []


# --- Finish ---


async def test_finishing_makes_the_room_available_and_records_the_end_hour(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    clock: FakeClock,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel, "in_progress")

    response = await client.post(finish_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["room_status"]) == ("done", "available")
    assert body["started_at"] == "2026-01-01T07:00:00Z"
    assert body["finished_at"] == "2026-01-01T08:00:00Z"
    assert await rows(session_factory, "SELECT status::text, finished_at FROM cleaning_tasks") == [
        ("done", clock.now())
    ]
    assert await room_status(session_factory) == "available"
    room_event, task_event = publisher.events
    assert (room_event.name.value, room_event.status, room_event.location_ids) == (
        "room.status_changed",
        "available",
        (hotel.centro,),
    )
    assert (task_event.status, task_event.location_ids) == ("done", (hotel.centro,))
    assert await rows(
        session_factory,
        "SELECT action, new_values->>'room_status' FROM audit_logs WHERE entity_type = 'cleaning_task'",
    ) == [("cleaning_task_finished", "available")]
    # It stays in «Mis tareas» as finished today.
    mine = await client.get("/api/limpieza/mis-tareas", headers=mari)
    assert [(card["id"], card["status"]) for card in mine.json()] == [(task_id, "done")]


async def test_finishing_with_an_open_blocking_report_leaves_the_room_out_of_service(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel, "in_progress")
    [(room_id,)] = await rows(session_factory, "SELECT id FROM rooms")
    await add_maintenance_report(
        session_factory, hotel_id, room_id, hotel.users["Lupe"], "Fuga", blocks_room=True,
        status="in_progress",
    )  # fmt: skip

    response = await client.post(finish_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    assert (response.json()["status"], response.json()["room_status"]) == ("done", "out_of_service")
    assert await room_status(session_factory) == "out_of_service"
    assert publisher.events[0].status == "out_of_service"


@pytest.mark.parametrize(
    ("status", "blocks_room"), [("open", False), ("in_progress", False), ("closed", True)]
)
async def test_a_non_blocking_or_closed_report_leaves_the_room_available(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    status: str,
    blocks_room: bool,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel, "in_progress")
    [(room_id,)] = await rows(session_factory, "SELECT id FROM rooms")
    await add_maintenance_report(
        session_factory, hotel_id, room_id, hotel.users["Lupe"], "Foco", status=status,
        blocks_room=blocks_room,
    )  # fmt: skip

    response = await client.post(finish_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    assert response.json()["room_status"] == "available"
    assert await room_status(session_factory) == "available"


@pytest.mark.parametrize("status", ["assigned", "done"])
async def test_finishing_from_any_status_but_in_progress_is_409_and_changes_nothing(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
    status: str,
):
    task_id = await new_task(
        create_room, session_factory, hotel_id, hotel, "101", status=status,
        assigned_to=hotel.users["Mari"],
        started_at="2026-01-01 06:00+00" if status == "done" else None,
        finished_at="2026-01-01 07:00+00" if status == "done" else None,
    )  # fmt: skip

    response = await client.post(finish_url(task_id), headers=mari)

    assert (response.status_code, response.json()["code"]) == (
        409,
        "cleaning_task_invalid_transition",
    )
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [(status,)]
    assert await room_status(session_factory) == "dirty"
    assert publisher.events == []


async def test_the_whole_flow_and_a_second_tap_on_terminar_is_409(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel)

    assert (await client.post(start_url(task_id), headers=mari)).status_code == 200
    assert (await client.post(finish_url(task_id), headers=mari)).status_code == 200
    again = await client.post(finish_url(task_id), headers=mari)

    assert (again.status_code, again.json()["code"]) == (409, "cleaning_task_invalid_transition")
    assert (
        len(
            await rows(
                session_factory, "SELECT 1 FROM audit_logs WHERE entity_type = 'cleaning_task'"
            )
        )
        == 2
    )


async def test_two_finishes_at_once_one_wins_and_the_other_gets_409(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel, "in_progress")

    first, second = await asyncio.gather(
        client.post(finish_url(task_id), headers=mari),
        client.post(finish_url(task_id), headers=mari),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    assert loser.json()["code"] == "cleaning_task_invalid_transition"
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [("done",)]
    assert (
        len(
            await rows(
                session_factory, "SELECT 1 FROM audit_logs WHERE action = 'cleaning_task_finished'"
            )
        )
        == 1
    )
    assert len(publisher.events) == 2  # one room event and one task event: only the winner's


async def test_a_task_reassigned_meanwhile_is_not_mine_anymore_and_changes_nothing(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel)
    reassigned = await client.post(
        f"/api/limpieza/tareas/{task_id}/asignar",
        json={"user_id": hotel.users["Lupe"]},
        headers=manager_headers,
    )
    assert reassigned.status_code == 200

    response = await client.post(start_url(task_id), headers=mari)

    assert response.status_code == 404
    assert await rows(session_factory, "SELECT status::text, assigned_to FROM cleaning_tasks") == [
        ("assigned", hotel.users["Lupe"])
    ]
    assert await room_status(session_factory) == "dirty"


# --- Whose task ---


async def test_somebody_elses_task_or_one_that_does_not_exist_is_404_for_everything(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    theirs = await assigned_task(create_room, session_factory, hotel_id, hotel, owner="Lupe")
    other_location = await new_task(
        create_room, session_factory, hotel_id, hotel, "201", location=hotel.norte,
        status="assigned", assigned_to=hotel.users["Nora"],
    )  # fmt: skip

    for task_id in (theirs, other_location, 999999):
        responses = [
            await client.post(start_url(task_id), headers=mari),
            await client.post(finish_url(task_id), headers=mari),
            await client.get(detail_url(task_id), headers=mari),
        ]
        assert [r.status_code for r in responses] == [404, 404, 404]
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks ORDER BY id") == [
        ("assigned",),
        ("assigned",),
    ]
    assert publisher.events == []


# --- Detail ---


async def test_the_detail_of_my_task_has_the_room_who_assigned_and_the_hours(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    task_id = await assigned_task(create_room, session_factory, hotel_id, hotel, "in_progress")

    response = await client.get(detail_url(task_id), headers=mari)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["id"], body["status"]) == (task_id, "in_progress")
    assert body["room"]["code"] == "101"
    assert body["room"]["location_name"] == "Centro"
    assert body["assignee"]["id"] == hotel.users["Mari"]
    assert body["started_at"] == "2026-01-01T07:00:00Z"


# --- Who may use it ---


async def test_the_front_desk_gets_403_and_without_a_session_it_is_401(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_user: CreateUser,
):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    receptionist = bearer(await login(client, "rosa@hotel.mx"))

    for headers in (manager_headers, receptionist):
        responses = [
            await client.post(start_url(1), headers=headers),
            await client.post(finish_url(1), headers=headers),
            await client.get(detail_url(1), headers=headers),
        ]
        assert [r.status_code for r in responses] == [403, 403, 403]
        assert {r.json()["code"] for r in responses} == {"forbidden"}
    anonymous = [
        await client.post(start_url(1)),
        await client.post(finish_url(1)),
        await client.get(detail_url(1)),
    ]
    assert [r.status_code for r in anonymous] == [401, 401, 401]


async def test_a_hotel_never_reaches_the_tasks_of_another(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: Factory,
    create_room_type,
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
    maid_a = bearer_header(hotel_a.users[UserRole.HOUSEKEEPING].token)
    task_b = await add_task(
        session_factory,
        hotel_b.hotel_id,
        room_id,
        "in_progress",
        assigned_to=hotel_b.users[UserRole.HOUSEKEEPING].id,
        started_at="2026-01-01 07:00+00",
    )

    responses = [
        await client.post(start_url(task_b), headers=maid_a),
        await client.post(finish_url(task_b), headers=maid_a),
        await client.get(detail_url(task_b), headers=maid_a),
    ]

    assert [r.status_code for r in responses] == [404, 404, 404]
    assert await rows(session_factory, "SELECT status::text FROM cleaning_tasks") == [
        ("in_progress",)
    ]
    assert await rows(session_factory, "SELECT status::text FROM rooms WHERE code = '101'") == [
        ("dirty",)
    ]
