"""HU-24: every change that moves a room on the status board emits `room.status_changed`."""

from collections.abc import Awaitable, Callable, Sequence

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent, RealtimeEventName
from tests.integration.conftest import Rooms

RESERVATIONS_URL = "/api/reservaciones"
ROOMS_URL = "/api/habitaciones"
Factory = async_sessionmaker[AsyncSession]
Reserve = Callable[..., Awaitable[int]]


class RecordingPublisher(RealtimeEventPublisher):
    def __init__(self) -> None:
        self.events: list[RealtimeEvent] = []

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        self.events.extend(events)

    def room_events(self) -> list[tuple[int, str | None]]:
        return [
            (event.entity_id, event.status)
            for event in self.events
            if event.name is RealtimeEventName.ROOM_STATUS_CHANGED
        ]


@pytest.fixture
def publisher(app: FastAPI) -> RecordingPublisher:
    recording = RecordingPublisher()
    app.dependency_overrides[dependencies.get_realtime_event_publisher] = lambda: recording
    return recording


async def execute(session_factory: Factory, sql: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(text(sql))


async def roll_back(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, to_status: str
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/regresar-estado",
        json={"to_status": to_status, "reason": "Se marcó por error", "confirmed": True},
        headers=headers,
    )


# --- Rollback from «En estancia» frees the occupied rooms ---


async def test_rolling_back_an_in_house_reservation_announces_its_rooms_as_available(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await reserve(rooms.first, status="in_house")
    await execute(session_factory, f"UPDATE rooms SET status = 'occupied' WHERE id = {rooms.first}")
    await execute(
        session_factory,
        "UPDATE reservation_rooms SET check_in_date = '2026-01-01', check_out_date = '2026-01-04'",
    )

    response = await roll_back(client, manager_headers, reservation_id, "confirmed")

    assert response.status_code == 200, response.text
    assert publisher.room_events() == [(rooms.first, "available")]
    assert [event.name.value for event in publisher.events] == [
        "reservation.changed",
        "room.status_changed",
    ]


async def test_only_the_rooms_that_were_occupied_are_announced(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await reserve(rooms.first, status="in_house")
    # A maintenance report put the room out of service: going back must not make it «Disponible».
    await execute(
        session_factory, f"UPDATE rooms SET status = 'out_of_service' WHERE id = {rooms.first}"
    )
    await execute(
        session_factory,
        "UPDATE reservation_rooms SET check_in_date = '2026-01-01', check_out_date = '2026-01-04'",
    )

    response = await roll_back(client, manager_headers, reservation_id, "confirmed")

    assert response.status_code == 200, response.text
    assert publisher.room_events() == []


async def test_a_rollback_that_does_not_touch_the_rooms_announces_none(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    publisher: RecordingPublisher,
):
    reservation_id = await reserve(rooms.first, status="confirmed")

    response = await roll_back(client, manager_headers, reservation_id, "pending_deposit")

    assert response.status_code == 200, response.text
    assert publisher.room_events() == []


# --- Closing, reopening or moving a room changes the board ---


async def test_deactivating_and_reactivating_a_room_announce_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    publisher: RecordingPublisher,
):
    url = f"{ROOMS_URL}/{rooms.first}"

    closed = await client.patch(url, json={"is_active": False}, headers=manager_headers)
    reopened = await client.patch(url, json={"is_active": True}, headers=manager_headers)

    assert closed.status_code == reopened.status_code == 200
    assert publisher.room_events() == [(rooms.first, "available")] * 2


async def test_moving_a_room_to_another_location_announces_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    create_location: Callable[..., Awaitable[int]],
    publisher: RecordingPublisher,
):
    other_location = await create_location("Torre Norte")

    moved = await client.patch(
        f"{ROOMS_URL}/{rooms.first}",
        json={"location_id": other_location},
        headers=manager_headers,
    )

    assert moved.status_code == 200, moved.text
    assert publisher.room_events() == [(rooms.first, "available")]


async def test_editing_only_the_notes_or_a_refused_deactivation_announce_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    publisher: RecordingPublisher,
):
    edited = await client.patch(
        f"{ROOMS_URL}/{rooms.first}", json={"notes": "Vista al jardín"}, headers=manager_headers
    )
    await reserve(rooms.second, status="confirmed")  # holds the room on a future date
    refused = await client.patch(
        f"{ROOMS_URL}/{rooms.second}", json={"is_active": False}, headers=manager_headers
    )

    assert edited.status_code == 200
    assert refused.status_code == 409
    assert publisher.events == []
