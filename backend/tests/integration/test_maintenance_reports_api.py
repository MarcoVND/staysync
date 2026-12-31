"""HU-28: POST/GET /api/mantenimiento, GET/PATCH /api/mantenimiento/{id} and POST .../cerrar."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.api import dependencies
from backend.domain.users import UserRole
from backend.infrastructure.storage import LocalFileStorage
from tests.integration.conftest import CreateRoom, CreateRoomType, CreateUser, bearer, login
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_cleaning_assignment_api import (
    RecordingPublisher,
    RecordingPush,
    add_task,
    rows,
)
from tests.integration.test_cleaning_assignment_api import push as push
from tests.integration.test_cleaning_taking_api import Factory, Hotel
from tests.integration.test_cleaning_taking_api import hotel as hotel
from tests.integration.test_cleaning_taking_api import mari as mari
from tests.integration.test_cleaning_taking_api import publisher as publisher
from tests.integration.test_room_board_api import add_maintenance_report
from tests.unit.photo_helpers import image_bytes

URL = "/api/mantenimiento"


@pytest.fixture(autouse=True)
def photos_folder(app: FastAPI, tmp_path: Path) -> Path:
    folder = tmp_path / "photos"
    storage = LocalFileStorage(folder)
    app.dependency_overrides[dependencies.get_file_storage] = lambda: storage
    return folder


def stored(folder: Path) -> list[Path]:
    return list(folder.rglob("*.jpg"))


@pytest.fixture
async def room(create_room: CreateRoom, hotel: Hotel) -> int:
    return await create_room(hotel.centro, hotel.room_type, "101")


@pytest.fixture
async def reception(client: httpx.AsyncClient, create_user: CreateUser) -> dict[str, str]:
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    return bearer(await login(client, "recepcion@hotel.mx"))


async def room_status(session_factory: Factory, room_id: int) -> str:
    return (
        await rows(session_factory, f"SELECT status::text FROM rooms WHERE id = {int(room_id)}")
    )[0][0]


async def report(client, headers, room_id: int, *, photo: bytes | None = None, **fields):
    return await client.post(
        URL,
        headers=headers,
        data={"room_id": str(room_id), "description": "Fuga en el baño", **fields},
        files={"photo": ("foto.jpg", photo, "image/jpeg")} if photo is not None else None,
    )


# --- Report ---


async def test_the_employee_reports_with_a_photo_and_the_room_leaves_the_service(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
    hotel: Hotel,
    session_factory: Factory,
    publisher: RecordingPublisher,
    push: RecordingPush,
    photos_folder: Path,
):
    response = await report(client, mari, room, photo=image_bytes("JPEG"), blocks_room="true")

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["status"], body["blocks_room"], body["has_photo"]) == ("open", True, True)
    assert body["room"]["status"] == "out_of_service"
    assert body["reported_by"]["full_name"] == "Mari"
    assert await room_status(session_factory, room) == "out_of_service"
    assert len(stored(photos_folder)) == 1
    photo = await client.get(f"{URL}/reportes/{body['id']}/foto", headers=manager_headers)
    assert photo.status_code == 200
    assert await rows(
        session_factory,
        "SELECT type::text, title, room_id, maintenance_report_id FROM staff_notifications",
    ) == [("maintenance_reported", "Falla reportada", room, body["id"])]
    assert len(push.sent) == 1
    assert [(e.name.value, e.location_ids) for e in publisher.events] == [
        ("maintenance_report.changed", (hotel.centro,)),
        ("room.status_changed", (hotel.centro,)),
        ("notification.created", ()),
    ]
    assert await rows(
        session_factory,
        "SELECT entity_id, user_id FROM audit_logs WHERE action = 'maintenance_reported'",
    ) == [(body["id"], hotel.users["Mari"])]


async def test_a_blocked_room_is_not_offered(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
):
    params = {"check_in": "2026-01-10", "check_out": "2026-01-12", "guests": 1}
    before = await client.get("/api/disponibilidad", params=params, headers=manager_headers)
    assert before.status_code == 200, before.text
    assert '"101"' in before.text

    await report(client, mari, room, blocks_room="true")

    after = await client.get("/api/disponibilidad", params=params, headers=manager_headers)
    assert '"101"' not in after.text


async def test_without_blocking_the_room_does_not_change(
    client: httpx.AsyncClient, mari: dict[str, str], room: int, session_factory: Factory
):
    response = await report(client, mari, room)

    assert response.status_code == 201, response.text
    assert response.json()["has_photo"] is False
    assert await room_status(session_factory, room) == "available"


async def test_the_employee_cannot_report_in_another_location_but_reception_can(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    reception: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    photos_folder: Path,
):
    other = await create_room(hotel.norte, hotel.room_type, "201")

    refused = await report(client, mari, other, photo=image_bytes("JPEG"))

    assert refused.status_code == 404
    assert refused.json()["details"] == {"resource": "room"}
    assert stored(photos_folder) == []
    assert (await report(client, reception, other)).status_code == 201


async def test_the_errors_come_next_to_their_field_and_save_nothing(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    room: int,
    session_factory: Factory,
    photos_folder: Path,
):
    for fields, photo, field in (
        ({"description": "  "}, None, "description"),
        ({}, b"not a photo", "photo"),
        ({"blocks_room": "quizá"}, None, "blocks_room"),
        ({}, b"x" * (10 * 1024 * 1024 + 5), "photo"),
    ):
        response = await report(client, mari, room, photo=photo, **fields)
        assert response.status_code == 422, response.text
        assert list(response.json()["details"]) == [field]
    assert await rows(session_factory, "SELECT id FROM maintenance_reports") == []
    assert stored(photos_folder) == []


async def test_a_failed_commit_leaves_no_orphan_photo(
    app: FastAPI,
    app_engine: AsyncEngine,
    client: httpx.AsyncClient,
    mari: dict[str, str],
    room: int,
    session_factory: Factory,
    photos_folder: Path,
):
    failed: list[int] = []

    def fail_commit(_connection):
        # Only the commit of the report: by then the photo is already in the folder.
        if stored(photos_folder):
            failed.append(1)
            raise RuntimeError("commit failed")

    event.listen(app_engine.sync_engine, "commit", fail_commit)
    try:
        with pytest.raises(RuntimeError, match="commit failed"):
            await report(client, mari, room, photo=image_bytes("JPEG"))
    finally:
        event.remove(app_engine.sync_engine, "commit", fail_commit)

    assert failed
    assert stored(photos_folder) == []
    assert await rows(session_factory, "SELECT id FROM maintenance_reports") == []


# --- Consult ---


async def test_the_list_filters_by_status_and_location_latest_first(
    client: httpx.AsyncClient,
    reception: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    room: int,
    create_room: CreateRoom,
    session_factory: Factory,
):
    north = await create_room(hotel.norte, hotel.room_type, "201")
    me = hotel.users["Mari"]
    first = await add_maintenance_report(session_factory, hotel_id, room, me, "Uno")
    second = await add_maintenance_report(
        session_factory, hotel_id, north, me, "Dos", status="in_progress"
    )
    third = await add_maintenance_report(
        session_factory, hotel_id, room, me, "Tres", status="closed"
    )

    async def ids(**params) -> list[int]:
        response = await client.get(URL, params=params, headers=reception)
        assert response.status_code == 200, response.text
        assert response.json()["total"] == len(response.json()["items"])
        return [item["id"] for item in response.json()["items"]]

    assert await ids() == [third, second, first]
    assert await ids(status=["open", "in_progress"]) == [second, first]
    assert await ids(status="closed") == [third]
    assert await ids(location_id=hotel.norte) == [second]
    detail = await client.get(f"{URL}/{first}", headers=reception)
    assert detail.json()["description"] == "Uno"


async def test_the_list_costs_the_same_queries_whatever_the_number_of_reports(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    room: int,
    app_engine: AsyncEngine,
    session_factory: Factory,
):
    me = hotel.users["Mari"]
    await add_maintenance_report(session_factory, hotel_id, room, me, "Uno")
    statements: list[str] = []

    def count(_connection, _cursor, statement, *_args):
        statements.append(statement)

    event.listen(app_engine.sync_engine, "before_cursor_execute", count)
    try:
        await client.get(URL, headers=manager_headers)
        small = len(statements)
        for number in range(15):
            await add_maintenance_report(session_factory, hotel_id, room, me, f"Falla {number}")
        statements.clear()
        response = await client.get(URL, headers=manager_headers)
    finally:
        event.remove(app_engine.sync_engine, "before_cursor_execute", count)

    assert response.json()["total"] == 16
    assert len(statements) == small


# --- Follow up ---


async def test_the_manager_starts_and_closes_and_the_room_is_available_again(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    report_id = (await report(client, mari, room, blocks_room="true")).json()["id"]
    publisher.events.clear()

    started = await client.patch(
        f"{URL}/{report_id}", json={"status": "in_progress"}, headers=manager_headers
    )
    again = await client.patch(
        f"{URL}/{report_id}", json={"status": "in_progress"}, headers=manager_headers
    )
    without_notes = await client.post(
        f"{URL}/{report_id}/cerrar", json={"resolution_notes": " "}, headers=manager_headers
    )
    closed = await client.post(
        f"{URL}/{report_id}/cerrar",
        json={"resolution_notes": "Se cambió el empaque"},
        headers=manager_headers,
    )
    closed_again = await client.post(
        f"{URL}/{report_id}/cerrar", json={"resolution_notes": "Otra"}, headers=manager_headers
    )

    assert started.json()["status"] == "in_progress"
    assert (again.status_code, again.json()["code"]) == (
        409,
        "maintenance_report_invalid_transition",
    )
    assert without_notes.json()["details"].keys() == {"resolution_notes"}
    body = closed.json()
    assert (body["status"], body["room"]["status"]) == ("closed", "available")
    assert body["resolution_notes"] == "Se cambió el empaque"
    assert body["closed_by"] is not None and body["closed_at"] is not None
    assert closed_again.status_code == 409
    assert await room_status(session_factory, room) == "available"
    assert [event_.status for event_ in publisher.events] == ["in_progress", "closed", "available"]
    assert [
        row[0]
        for row in await rows(
            session_factory,
            "SELECT action FROM audit_logs WHERE entity_type = 'maintenance_report' ORDER BY id",
        )
    ] == ["maintenance_reported", "maintenance_report_started", "maintenance_report_closed"]


@pytest.mark.parametrize(
    ("task", "expected"), [("pending", "dirty"), ("assigned", "dirty"), ("in_progress", "cleaning")]
)
async def test_a_room_with_an_open_cleaning_task_recovers_that_status(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
    hotel: Hotel,
    hotel_id: int,
    session_factory: Factory,
    task: str,
    expected: str,
):
    await add_task(
        session_factory, hotel_id, room, task,
        assigned_to=None if task == "pending" else hotel.users["Mari"],
        started_at="2026-01-01 07:30+00" if task == "in_progress" else None,
    )  # fmt: skip
    report_id = (await report(client, mari, room, blocks_room="true")).json()["id"]

    closed = await client.post(
        f"{URL}/{report_id}/cerrar", json={"resolution_notes": "Listo"}, headers=manager_headers
    )

    assert closed.json()["room"]["status"] == expected
    assert await room_status(session_factory, room) == expected


async def test_a_room_with_a_guest_in_it_is_occupied_again(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
    reserve: Callable[..., Awaitable[int]],
):
    await reserve(room, status="in_house")
    report_id = (await report(client, mari, room, blocks_room="true")).json()["id"]

    closed = await client.post(
        f"{URL}/{report_id}/cerrar", json={"resolution_notes": "Listo"}, headers=manager_headers
    )

    assert closed.json()["room"]["status"] == "occupied"


async def test_starting_the_cleaning_of_a_blocked_room_keeps_it_out_of_service(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    room: int,
    hotel: Hotel,
    hotel_id: int,
    session_factory: Factory,
):
    task_id = await add_task(
        session_factory, hotel_id, room, "assigned", assigned_to=hotel.users["Mari"]
    )
    await report(client, mari, room, blocks_room="true")

    started = await client.post(f"/api/limpieza/tareas/{task_id}/iniciar", headers=mari)

    assert started.json()["room_status"] == "out_of_service"
    assert await room_status(session_factory, room) == "out_of_service"


async def test_two_reports_closed_at_once_release_the_room(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    room: int,
    session_factory: Factory,
):
    ids = [(await report(client, mari, room, blocks_room="true")).json()["id"] for _ in range(2)]

    responses = await asyncio.gather(
        *(
            client.post(
                f"{URL}/{report_id}/cerrar",
                json={"resolution_notes": "Listo"},
                headers=manager_headers,
            )
            for report_id in ids
        )
    )

    assert [response.status_code for response in responses] == [200, 200]
    # The first one leaves it blocked by the other; the last one gives it back.
    assert sorted(r.json()["room"]["status"] for r in responses) == ["available", "out_of_service"]
    assert await room_status(session_factory, room) == "available"


# --- Permissions and tenants ---


async def test_reception_only_consults_and_cleaning_only_reports(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    reception: dict[str, str],
    room: int,
):
    report_id = (await report(client, mari, room)).json()["id"]
    reads = [("GET", URL, None), ("GET", f"{URL}/{report_id}", None)]
    writes = [
        ("PATCH", f"{URL}/{report_id}", {"status": "in_progress"}),
        ("POST", f"{URL}/{report_id}/cerrar", {"resolution_notes": "Listo"}),
    ]

    async def statuses(calls, headers) -> set[int]:
        return {
            (await client.request(method, url, json=body, headers=headers)).status_code
            for method, url, body in calls
        }

    assert await statuses(reads, reception) == {200}
    assert await statuses(writes, reception) == {403}
    assert await statuses(reads + writes, mari) == {403}
    assert await statuses(reads + writes, {}) == {401}
    assert (await report(client, {}, room)).status_code == 401


async def test_the_reports_of_another_hotel_do_not_exist(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: Factory,
):
    room_type = await create_room_type("Doble", hotel=two_hotels.b.hotel_id)
    room_b = await create_room(
        two_hotels.b.location_id, room_type, "101", hotel=two_hotels.b.hotel_id
    )
    report_b = await add_maintenance_report(
        session_factory, two_hotels.b.hotel_id, room_b, two_hotels.b.manager.id, "De B"
    )
    headers = bearer_header(two_hotels.a.manager.token)

    assert (await report(client, headers, room_b)).status_code == 404
    assert (await client.get(URL, headers=headers)).json()["items"] == []
    for method, path, body in (
        ("GET", "", None),
        ("PATCH", "", {"status": "in_progress"}),
        ("POST", "/cerrar", {"resolution_notes": "Listo"}),
    ):
        response = await client.request(
            method, f"{URL}/{report_b}{path}", json=body, headers=headers
        )
        assert response.status_code == 404
    async with session_factory() as session:
        status = await session.scalar(text("SELECT status::text FROM maintenance_reports"))
    assert status == "open"
