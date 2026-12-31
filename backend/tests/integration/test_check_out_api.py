"""HU-20: GET /api/reservaciones/{id}/estado-cuenta and POST /api/reservaciones/{id}/checkout."""

import asyncio
from collections.abc import Sequence
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.domain.cleaning import StaffNotification
from backend.domain.ports import PushNotifier, RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.unit.fakes import FakeClock

RESERVATIONS_URL = "/api/reservaciones"
SHIFTS_URL = "/api/caja/turnos"
Factory = async_sessionmaker[AsyncSession]
# 3 nights of 800 in a double room: the lodging of a room is 2400.
ROOM_TOTAL = Decimal("2400.00")


class RecordingPublisher(RealtimeEventPublisher):
    def __init__(self) -> None:
        self.events: list[RealtimeEvent] = []

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        self.events.extend(events)


@pytest.fixture
def publisher(app: FastAPI) -> RecordingPublisher:
    recording = RecordingPublisher()
    app.dependency_overrides[dependencies.get_realtime_event_publisher] = lambda: recording
    return recording


class RecordingPush(PushNotifier):
    def __init__(self) -> None:
        self.sent: list[StaffNotification] = []

    async def send(self, notification: StaffNotification) -> None:
        self.sent.append(notification)


@pytest.fixture
def push(app: FastAPI) -> RecordingPush:
    recording = RecordingPush()
    app.dependency_overrides[dependencies.get_push_notifier] = lambda: recording
    return recording


def statement_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/estado-cuenta"


def check_out_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/checkout"


async def rows(session_factory: Factory, sql: str) -> list[tuple]:
    async with session_factory() as session:
        return [tuple(row) for row in (await session.execute(text(sql))).all()]


async def scalar(session_factory: Factory, sql: str) -> object:
    return (await rows(session_factory, sql))[0][0]


async def execute(session_factory: Factory, sql: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(text(sql))


@pytest.fixture
async def shift(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
) -> int:
    location_id = await create_location("Sucursal Caja")
    response = await client.post(
        SHIFTS_URL,
        json={"location_id": location_id, "opening_float": "0"},
        headers=manager_headers,
    )
    assert response.status_code == 201
    return int(response.json()["id"])


async def pay(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, amount: str
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/pagos",
        json={
            "concept": "balance",
            "lines": [{"method": "cash", "amount": amount, "amount_received": amount}],
        },
        headers=headers,
    )


async def in_house(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    session_factory: Factory,
    *room_ids: int,
    departs: str = "2026-01-04",
) -> int:
    """A reservation «En estancia» with its rooms occupied; 3 nights of 800 per room, leaving on `departs`."""
    response = await create_reservation(client, headers, *room_ids)
    assert response.status_code == 201, response.text
    reservation_id = int(response.json()["id"])
    await execute(
        session_factory,
        f"UPDATE reservation_rooms SET check_in_date = DATE '{departs}' - 3, "
        f"check_out_date = '{departs}' WHERE reservation_id = {reservation_id}",
    )
    await execute(
        session_factory,
        f"UPDATE reservations SET status = 'in_house' WHERE id = {reservation_id}",
    )
    ids = ", ".join(str(room_id) for room_id in room_ids)
    await execute(session_factory, f"UPDATE rooms SET status = 'occupied' WHERE id IN ({ids})")
    return reservation_id


async def settle(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, amount: str
) -> None:
    assert (await pay(client, headers, reservation_id, amount)).status_code == 201


async def suggestion_of(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int
) -> dict | None:
    response = await client.get(statement_url(reservation_id), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["late_checkout_suggestion"]


# --- The account statement ---


async def test_the_statement_shows_lodging_charges_payments_and_totals(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    charge = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/cargos",
        json={"description": "Lavandería", "quantity": 2, "unit_amount": "50"},
        headers=manager_headers,
    )
    assert charge.status_code == 201
    await settle(client, manager_headers, reservation_id, "1000.00")
    split = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/pagos",
        json={
            "concept": "balance",
            "lines": [
                {"method": "cash", "amount": "300.00", "amount_received": "300.00"},
                {"method": "transfer", "amount": "200.00", "reference": "SPEI-1"},
            ],
        },
        headers=manager_headers,
    )
    assert split.status_code == 201, split.text

    response = await client.get(statement_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["reservation_id"], body["status"]) == (reservation_id, "in_house")
    assert body["hotel_timezone"] == "America/Mexico_City"
    assert [
        (room["room_code"], len(room["nights"]), Decimal(room["total"])) for room in body["rooms"]
    ] == [
        ("101", 3, ROOM_TOTAL),
        ("102", 3, ROOM_TOTAL),
    ]
    assert [night["night"] for night in body["rooms"][0]["nights"]] == [
        "2026-03-10",
        "2026-03-11",
        "2026-03-12",
    ]
    assert [(item["description"], Decimal(item["subtotal"])) for item in body["charges"]] == [
        ("Lavandería", Decimal(100))
    ]
    assert [
        [(line["method"], Decimal(line["amount"])) for line in pay_["lines"]]
        for pay_ in body["payments"]
    ] == [
        [("cash", Decimal(1000))],
        [("cash", Decimal(300)), ("transfer", Decimal(200))],
    ]
    account = body["account"]
    assert (
        Decimal(account["lodging_total"]),
        Decimal(account["charges_total"]),
        Decimal(account["total"]),
        Decimal(account["paid_total"]),
        Decimal(account["balance_due"]),
    ) == (Decimal(4800), Decimal(100), Decimal(4900), Decimal(1500), Decimal(3400))


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(statement_url(999), headers=manager_headers)).status_code == 404
    assert (await client.post(check_out_url(999), headers=manager_headers)).status_code == 404


# --- The late check-out suggestion ---


async def test_no_suggestion_before_the_check_out_time_of_the_departure_day(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    # 2026-01-01 08:00 UTC is 02:00 in Mexico City: well before 12:00.
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2026-01-01"
    )

    assert await suggestion_of(client, manager_headers, reservation_id) is None


async def test_the_suggestion_starts_right_after_the_check_out_time(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
    clock: FakeClock,
):
    await execute(
        session_factory,
        "UPDATE extra_charge_types SET suggested_amount = 300 WHERE system_code = 'late_checkout'",
    )
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2026-01-01"
    )
    # The clock is 02:00 in Mexico City: the check-out time moves around it.
    await execute(session_factory, "UPDATE hotel_settings SET check_out_time = '02:01'")
    just_before = await suggestion_of(client, manager_headers, reservation_id)
    await execute(session_factory, "UPDATE hotel_settings SET check_out_time = '02:00'")
    at_the_time = await suggestion_of(client, manager_headers, reservation_id)
    await execute(session_factory, "UPDATE hotel_settings SET check_out_time = '01:59'")
    just_after = await suggestion_of(client, manager_headers, reservation_id)

    assert just_before is None
    assert at_the_time is None
    assert just_after is not None
    assert just_after["name"] == "Salida tardía"
    assert Decimal(just_after["suggested_amount"]) == 300
    assert just_after["extra_charge_type_id"] == await scalar(
        session_factory, "SELECT id FROM extra_charge_types WHERE system_code = 'late_checkout'"
    )
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_charges") == 0


async def test_the_suggestion_uses_the_time_zone_and_time_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2026-01-01"
    )
    # Mexico City 02:00: not late. A check-out time at 01:00 makes it late.
    assert await suggestion_of(client, manager_headers, reservation_id) is None
    await execute(session_factory, "UPDATE hotel_settings SET check_out_time = '01:00'")
    assert await suggestion_of(client, manager_headers, reservation_id) is not None
    # Tokyo is UTC+9: it is 17:00 of January 1 there, past a 12:00 check-out time.
    await execute(
        session_factory,
        "UPDATE hotel_settings SET check_out_time = '12:00', timezone = 'Asia/Tokyo'",
    )
    assert await suggestion_of(client, manager_headers, reservation_id) is not None
    # Honolulu is UTC-10: it is still 22:00 of December 31, before the departure day.
    await execute(session_factory, "UPDATE hotel_settings SET timezone = 'Pacific/Honolulu'")
    assert await suggestion_of(client, manager_headers, reservation_id) is None


async def test_a_departure_day_already_gone_is_always_late(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2025-12-31"
    )

    assert await suggestion_of(client, manager_headers, reservation_id) is not None


async def test_the_departure_day_is_the_one_of_the_last_room_to_leave(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second, departs="2025-12-31"
    )
    await execute(
        session_factory,
        "UPDATE reservation_rooms SET check_out_date = '2026-01-03' "
        f"WHERE reservation_id = {reservation_id} AND room_id = {rooms.second}",
    )

    assert await suggestion_of(client, manager_headers, reservation_id) is None


async def test_no_suggestion_when_the_charge_is_inactive_or_already_in_the_account(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2025-12-31"
    )
    suggestion = await suggestion_of(client, manager_headers, reservation_id)
    assert suggestion is not None

    await execute(
        session_factory,
        "UPDATE extra_charge_types SET is_active = false WHERE system_code = 'late_checkout'",
    )
    inactive = await suggestion_of(client, manager_headers, reservation_id)
    await execute(
        session_factory,
        "UPDATE extra_charge_types SET is_active = true WHERE system_code = 'late_checkout'",
    )
    added = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/cargos",
        json={"extra_charge_type_id": suggestion["extra_charge_type_id"], "quantity": 1},
        headers=manager_headers,
    )
    charged = await suggestion_of(client, manager_headers, reservation_id)

    assert inactive is None
    assert added.status_code == 201, added.text
    assert charged is None


async def test_no_suggestion_when_the_reservation_is_not_in_house(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2025-12-31"
    )
    await execute(
        session_factory, f"UPDATE reservations SET status = 'confirmed' WHERE id = {reservation_id}"
    )

    assert await suggestion_of(client, manager_headers, reservation_id) is None


# --- The check-out ---


async def test_check_out_closes_the_stay_and_leaves_the_rooms_dirty_with_a_cleaning_task_each(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    clock: FakeClock,
    publisher: RecordingPublisher,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    await settle(client, manager_headers, reservation_id, "4800.00")
    publisher.events.clear()  # the payment announced the reservation already

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "reservation_id": reservation_id,
        "status": "completed",
        "dirty_room_ids": [rooms.first, rooms.second],
        "cleaning_task_room_ids": [rooms.first, rooms.second],
    }
    assert await rows(
        session_factory,
        f"SELECT status::text, actual_check_out_at FROM reservations WHERE id = {reservation_id}",
    ) == [("completed", clock.now())]
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("dirty",),
        ("dirty",),
    ]
    assert await rows(
        session_factory,
        "SELECT t.room_id, t.status::text, t.assigned_to, rr.reservation_id FROM cleaning_tasks t "
        "JOIN reservation_rooms rr ON rr.id = t.reservation_room_id ORDER BY t.room_id",
    ) == [
        (rooms.first, "pending", None, reservation_id),
        (rooms.second, "pending", None, reservation_id),
    ]
    assert await rows(
        session_factory,
        "SELECT from_status::text, to_status::text, is_rollback, changed_by IS NOT NULL "
        f"FROM reservation_status_history WHERE reservation_id = {reservation_id} ORDER BY id DESC LIMIT 1",
    ) == [("in_house", "completed", False, True)]
    audit = await rows(
        session_factory,
        "SELECT entity_type, entity_id, user_id IS NOT NULL, new_values->>'status' "
        "FROM audit_logs WHERE action = 'reservation_checked_out'",
    )
    assert audit == [("reservation", reservation_id, True, "completed")]
    first_task, second_task = (
        row[0]
        for row in await rows(session_factory, "SELECT id FROM cleaning_tasks ORDER BY room_id")
    )
    assert [
        (event.name.value, event.entity_id, event.status) for event in publisher.events[:5]
    ] == [
        ("reservation.changed", reservation_id, "completed"),
        ("room.status_changed", rooms.first, "dirty"),
        ("room.status_changed", rooms.second, "dirty"),
        ("cleaning_task.changed", first_task, "pending"),
        ("cleaning_task.changed", second_task, "pending"),
    ]
    notices = await rows(session_factory, "SELECT id, user_id FROM staff_notifications ORDER BY id")
    assert [
        (event.name.value, event.entity_id, event.user_id) for event in publisher.events[5:]
    ] == [("notification.created", *notice) for notice in notices]
    assert [event.room_id for event in publisher.events if event.room_id] == [
        rooms.first,
        rooms.second,
        rooms.first,
        rooms.second,
    ]
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    assert detail.json()["status"] == "completed"
    assert "check_out" not in detail.json()["allowed_actions"]


async def test_an_open_cleaning_task_is_reused_and_a_closed_one_does_not_block(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    await settle(client, manager_headers, reservation_id, "4800.00")
    for room_id, status in ((rooms.first, "pending"), (rooms.second, "cancelled")):
        await execute(
            session_factory,
            "INSERT INTO cleaning_tasks (hotel_id, room_id, status) "
            f"SELECT hotel_id, id, '{status}' FROM rooms WHERE id = {room_id}",
        )

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    assert response.json()["cleaning_task_room_ids"] == [rooms.second]
    assert await rows(
        session_factory,
        "SELECT room_id, status::text, reservation_room_id IS NULL FROM cleaning_tasks ORDER BY id",
    ) == [
        (rooms.first, "pending", True),
        (rooms.second, "cancelled", True),
        (rooms.second, "pending", False),
    ]
    assert [
        event.room_id for event in publisher.events if event.name.value == "cleaning_task.changed"
    ] == [rooms.second]


async def test_check_out_tells_each_active_employee_of_the_location_about_each_new_task(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    create_user: CreateUser,
    create_location: CreateLocation,
    push: RecordingPush,
):
    location = await scalar(
        session_factory, f"SELECT location_id FROM rooms WHERE id = {rooms.first}"
    )
    other_location = await create_location("Torre Norte")
    staff = {}
    for name, place, active in (
        ("mari", location, True),
        ("lupe", location, True),
        ("ines", location, False),
        ("nora", other_location, True),
    ):
        staff[name] = await create_user(
            email=f"{name}@hotel.mx",
            role=UserRole.HOUSEKEEPING,
            full_name=name,
            location_id=place,
            is_active=active,
        )
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    await settle(client, manager_headers, reservation_id, "4800.00")

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    notices = await rows(
        session_factory,
        "SELECT n.user_id, n.type::text, n.title, n.body, n.room_id, t.room_id, n.read_at "
        "FROM staff_notifications n JOIN cleaning_tasks t ON t.id = n.cleaning_task_id "
        "ORDER BY n.room_id, n.user_id",
    )
    assert sorted((user, room) for user, _, _, _, room, _, _ in notices) == sorted(
        (staff[name], room) for name in ("mari", "lupe") for room in (rooms.first, rooms.second)
    )
    assert {(kind, title, read) for _, kind, title, _, _, _, read in notices} == {
        ("room_dirty", "Habitación sucia", None)
    }
    assert all(room == task_room for _, _, _, _, room, task_room, _ in notices)
    assert "101" in next(body for _, _, _, body, room, _, _ in notices if room == rooms.first)
    assert sorted((n.user_id, n.room_id) for n in push.sent) == sorted(
        (user, room) for user, _, _, _, room, _, _ in notices
    )


async def test_a_reused_task_does_not_notify_again(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    create_user: CreateUser,
    push: RecordingPush,
):
    location = await scalar(
        session_factory, f"SELECT location_id FROM rooms WHERE id = {rooms.first}"
    )
    maid = await create_user(
        email="mari@hotel.mx", role=UserRole.HOUSEKEEPING, full_name="Mari", location_id=location
    )
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    await settle(client, manager_headers, reservation_id, "4800.00")
    await execute(
        session_factory,
        "INSERT INTO cleaning_tasks (hotel_id, room_id, status) "
        f"SELECT hotel_id, id, 'pending' FROM rooms WHERE id = {rooms.first}",
    )

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    assert await rows(session_factory, "SELECT user_id, room_id FROM staff_notifications") == [
        (maid, rooms.second)
    ]
    assert [(n.user_id, n.room_id) for n in push.sent] == [(maid, rooms.second)]


async def test_check_out_without_cleaning_staff_in_the_location_notifies_nobody(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    push: RecordingPush,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2400.00")

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    assert await rows(session_factory, "SELECT 1 FROM staff_notifications") == []
    assert push.sent == []


async def test_a_room_out_of_service_is_not_made_dirty(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, rooms.second
    )
    await settle(client, manager_headers, reservation_id, "4800.00")
    await execute(
        session_factory, f"UPDATE rooms SET status = 'out_of_service' WHERE id = {rooms.second}"
    )

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200, response.text
    assert response.json()["dirty_room_ids"] == [rooms.first]
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("dirty",),
        ("out_of_service",),
    ]
    assert await scalar(session_factory, "SELECT count(*) FROM cleaning_tasks") == 1


async def test_check_out_with_a_balance_is_a_409_and_changes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2000.00")
    publisher.events.clear()

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "balance_due"
    assert "saldo" in body["message"].lower()
    assert body["details"] == {"balance_due": "400.00"}
    assert await scalar(session_factory, "SELECT status::text FROM reservations") == "in_house"
    assert (
        await scalar(session_factory, "SELECT status::text FROM rooms WHERE code = '101'")
        == "occupied"
    )
    assert await scalar(session_factory, "SELECT count(*) FROM cleaning_tasks") == 0
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM audit_logs WHERE action = 'reservation_checked_out'",
        )
        == 0
    )
    assert publisher.events == []


async def test_an_overpaid_account_is_not_settled_either(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2400.00")
    await execute(
        session_factory,
        f"UPDATE payment_lines SET amount = 2500, amount_received = 2500 WHERE payment_id IN "
        f"(SELECT id FROM payments WHERE reservation_id = {reservation_id})",
    )

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "balance_due"


async def test_the_late_check_out_charge_added_from_the_suggestion_must_be_paid_before_closing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    await execute(
        session_factory,
        "UPDATE extra_charge_types SET suggested_amount = 300 WHERE system_code = 'late_checkout'",
    )
    reservation_id = await in_house(
        client, manager_headers, session_factory, rooms.first, departs="2025-12-31"
    )
    await settle(client, manager_headers, reservation_id, "2400.00")
    suggestion = await suggestion_of(client, manager_headers, reservation_id)
    assert suggestion is not None

    await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/cargos",
        json={"extra_charge_type_id": suggestion["extra_charge_type_id"], "quantity": 1},
        headers=manager_headers,
    )
    refused = await client.post(check_out_url(reservation_id), headers=manager_headers)
    await settle(client, manager_headers, reservation_id, "300.00")
    closed = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert refused.status_code == 409
    assert refused.json()["details"] == {"balance_due": "300.00"}
    assert closed.status_code == 200


@pytest.mark.parametrize("status", ["pending_deposit", "confirmed", "completed", "no_show"])
async def test_only_a_reservation_in_house_can_check_out(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
    status: str,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await execute(
        session_factory, f"UPDATE reservations SET status = '{status}' WHERE id = {reservation_id}"
    )

    response = await client.post(check_out_url(reservation_id), headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "check_out_not_allowed"
    assert await scalar(session_factory, "SELECT count(*) FROM cleaning_tasks") == 0


async def test_two_check_outs_at_the_same_time_leave_one_history_entry_and_one_task(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2400.00")

    first, second = await asyncio.gather(
        client.post(check_out_url(reservation_id), headers=manager_headers),
        client.post(check_out_url(reservation_id), headers=manager_headers),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM reservation_status_history WHERE to_status = 'completed'",
        )
        == 1
    )
    assert await scalar(session_factory, "SELECT count(*) FROM cleaning_tasks") == 1


# --- Permissions and tenants ---


async def test_check_out_is_an_allowed_action_only_while_in_house(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    url = f"{RESERVATIONS_URL}/{reservation_id}"
    in_stay = await client.get(url, headers=manager_headers)
    await execute(
        session_factory, f"UPDATE reservations SET status = 'confirmed' WHERE id = {reservation_id}"
    )
    confirmed = await client.get(url, headers=manager_headers)

    assert "check_out" in in_stay.json()["allowed_actions"]
    assert "check_out" not in confirmed.json()["allowed_actions"]


async def test_the_receptionist_checks_out_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_user: CreateUser,
    create_location: CreateLocation,
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2400.00")
    location_id = await create_location("Sede del personal")
    headers = {}
    for role in (UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING):
        await create_user(email=f"{role.value}@hotel.mx", role=role, location_id=location_id)
        headers[role] = bearer(await login(client, f"{role.value}@hotel.mx"))

    cleaning_statement = await client.get(
        statement_url(reservation_id), headers=headers[UserRole.HOUSEKEEPING]
    )
    cleaning_check_out = await client.post(
        check_out_url(reservation_id), headers=headers[UserRole.HOUSEKEEPING]
    )
    still_open = await scalar(session_factory, "SELECT status::text FROM reservations")
    receptionist_statement = await client.get(
        statement_url(reservation_id), headers=headers[UserRole.RECEPTIONIST]
    )
    receptionist = await client.post(
        check_out_url(reservation_id), headers=headers[UserRole.RECEPTIONIST]
    )

    assert cleaning_statement.status_code == 403
    assert cleaning_check_out.status_code == 403
    assert still_open == "in_house"
    assert receptionist_statement.status_code == 200
    assert receptionist.status_code == 200


async def test_another_hotel_cannot_read_nor_close_the_account(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    two_hotels: TwoHotels,
    session_factory: Factory,
):
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    await settle(client, manager_headers, reservation_id, "2400.00")
    other = bearer_header(two_hotels.a.manager.token)

    statement = await client.get(statement_url(reservation_id), headers=other)
    check_out = await client.post(check_out_url(reservation_id), headers=other)

    assert statement.status_code == 404
    assert check_out.status_code == 404
    assert await scalar(session_factory, "SELECT status::text FROM reservations") == "in_house"
    assert await scalar(session_factory, "SELECT count(*) FROM cleaning_tasks") == 0
