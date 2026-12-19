"""HU-18: POST /api/reservaciones/{id}/checkin/cotizar and /checkin."""

import asyncio
from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateLocation,
    CreateUser,
    Rooms,
    bearer,
    login,
)
from tests.integration.reservations_helpers import create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.unit.fakes import FakeClock

RESERVATIONS_URL = "/api/reservaciones"
SHIFTS_URL = "/api/caja/turnos"
# 3 nights of 800 in a double room (2 included, 4 maximum): total 2400, deposit 1200.
# The extra person costs 150 per night: one more person for the 3 nights is 450.
DEPOSIT = "1200.00"
Factory = async_sessionmaker[AsyncSession]
ID_DOCUMENT = {"id_document_type": "ine", "id_document_number": "  IDMEX1234567  "}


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


def check_in_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/checkin"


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
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    amount: str,
    concept: str = "balance",
    **body: object,
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/pagos",
        json={
            "concept": concept,
            "lines": [{"method": "cash", "amount": amount, "amount_received": amount}],
        }
        | body,
        headers=headers,
    )


async def confirmed_today(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    session_factory: Factory,
    *room_ids: int,
    guests: int = 2,
) -> int:
    """Confirmed reservation whose check-in day is today (2026-01-01); 3 nights of 800."""
    response = await create_reservation(client, headers, *room_ids, guests=guests)
    assert response.status_code == 201, response.text
    reservation_id = int(response.json()["id"])
    await execute(
        session_factory,
        "UPDATE reservation_rooms SET check_in_date = '2026-01-01', check_out_date = '2026-01-04' "
        f"WHERE reservation_id = {reservation_id}",
    )
    await execute(
        session_factory,
        "UPDATE reservation_room_nights SET night_date = night_date - 68 WHERE reservation_room_id "
        f"IN (SELECT id FROM reservation_rooms WHERE reservation_id = {reservation_id})",
    )
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=headers)
    deposit = detail.json()["account"]["deposit_required"]
    assert (await pay(client, headers, reservation_id, deposit, "deposit")).status_code == 201
    return reservation_id


async def reservation_room_ids(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int
) -> list[int]:
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=headers)
    return [room["id"] for room in detail.json()["rooms"]]


def people(room_ids: list[int], *guests: int) -> dict[str, object]:
    return {
        "rooms": [
            {"reservation_room_id": room_id, "guests": count}
            for room_id, count in zip(room_ids, guests, strict=True)
        ]
    }


async def quote(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, body: dict[str, object]
) -> httpx.Response:
    return await client.post(f"{check_in_url(reservation_id)}/cotizar", json=body, headers=headers)


async def check_in(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, **body: object
) -> httpx.Response:
    return await client.post(check_in_url(reservation_id), json=ID_DOCUMENT | body, headers=headers)


@pytest.fixture(autouse=True)
async def extra_person_price(session_factory: Factory, rooms: Rooms) -> None:
    await execute(session_factory, "UPDATE room_types SET extra_person_price = 150")


async def settle_balance(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, amount: str = "1200.00"
) -> None:
    assert (await pay(client, headers, reservation_id, amount)).status_code == 201


async def status_of(session_factory: Factory, reservation_id: int) -> str:
    return str(
        await scalar(
            session_factory, f"SELECT status::text FROM reservations WHERE id = {reservation_id}"
        )
    )


# --- Quote ---


async def test_the_quote_without_extra_people_charges_nothing_and_shows_the_account(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)

    response = await quote(client, manager_headers, reservation_id, people(room_ids, 2))

    assert response.status_code == 200, response.text
    body = response.json()
    assert Decimal(body["additional_charge_total"]) == 0
    assert (Decimal(body["total"]), Decimal(body["paid_total"]), Decimal(body["balance_due"])) == (
        Decimal("2400"),
        Decimal("1200"),
        Decimal("1200"),
    )
    assert body["rooms"][0]["guests"] == 2
    assert body["rooms"][0]["included_capacity"] == 2
    assert body["rooms"][0]["max_capacity"] == 4


async def test_the_quote_adds_the_extra_person_charge_per_night_and_saves_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)

    response = await quote(client, manager_headers, reservation_id, people(room_ids, 3))

    body = response.json()
    assert body["rooms"][0]["additional_persons"] == 1
    assert body["rooms"][0]["nights"] == 3
    assert Decimal(body["additional_charge_total"]) == 450
    assert Decimal(body["total"]) == 2850
    assert Decimal(body["balance_due"]) == 1650
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_charges") == 0
    assert await status_of(session_factory, reservation_id) == "confirmed"


async def test_people_already_booked_as_extra_are_not_charged_again(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    # Booked with 3 people: the nights already carry the extra person (800 + 150 per night).
    reservation_id = await confirmed_today(
        client, manager_headers, session_factory, rooms.first, guests=3
    )
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)

    same = await quote(client, manager_headers, reservation_id, people(room_ids, 3))
    more = await quote(client, manager_headers, reservation_id, people(room_ids, 4))

    assert Decimal(same.json()["additional_charge_total"]) == 0
    assert Decimal(same.json()["total"]) == 2850
    assert Decimal(more.json()["additional_charge_total"]) == 450
    assert Decimal(more.json()["total"]) == 3300


async def test_fewer_people_than_booked_refund_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(
        client, manager_headers, session_factory, rooms.first, guests=3
    )
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)

    response = await quote(client, manager_headers, reservation_id, people(room_ids, 1))

    assert Decimal(response.json()["additional_charge_total"]) == 0
    assert Decimal(response.json()["total"]) == 2850


async def test_more_people_than_the_maximum_capacity_is_a_422_next_to_guests(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)

    over = await quote(client, manager_headers, reservation_id, people(room_ids, 5))
    none = await quote(client, manager_headers, reservation_id, people(room_ids, 0))

    assert over.status_code == 422
    assert "guests" in str(over.json())
    assert "máximo 4" in over.text
    assert none.status_code == 422


async def test_a_room_that_is_not_of_the_reservation_is_refused(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)

    response = await quote(client, manager_headers, reservation_id, people([999999], 2))

    assert response.status_code == 422


# --- Check-in ---


async def test_check_in_records_everything_in_one_transaction(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
    clock: FakeClock,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)
    # One more person: the guest pays the balance and the extra charge BEFORE the check-in.
    guests = people(room_ids, 3)
    assert (
        await pay(
            client,
            manager_headers,
            reservation_id,
            "1650.00",
            check_in_guests=guests["rooms"],
        )
    ).status_code == 201

    publisher.events.clear()  # the creation and the payment announce the reservation too

    response = await check_in(client, manager_headers, reservation_id, **guests)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reservation"]["status"] == "in_house"
    assert Decimal(body["additional_charge_total"]) == 450
    assert body["reservation"]["actual_check_in_at"].startswith("2026-01-01T08:00:00")
    assert Decimal(body["reservation"]["account"]["balance_due"]) == 0
    assert await rows(
        session_factory,
        "SELECT status::text, actual_check_in_at, id_document_type::text, id_document_number "
        f"FROM reservations WHERE id = {reservation_id}",
    ) == [("in_house", clock.now(), "ine", "IDMEX1234567")]
    assert await rows(
        session_factory,
        f"SELECT guests_count FROM reservation_rooms WHERE reservation_id = {reservation_id}",
    ) == [(3,)]
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("occupied",),
        ("available",),
    ]
    assert await rows(
        session_factory,
        "SELECT t.system_code, c.quantity, c.unit_amount, c.reservation_room_id "
        "FROM reservation_charges c JOIN extra_charge_types t ON t.id = c.extra_charge_type_id",
    ) == [("additional_person", 1, Decimal("450.00"), room_ids[0])]
    assert await rows(
        session_factory,
        "SELECT from_status::text, to_status::text, is_rollback, changed_by IS NOT NULL "
        f"FROM reservation_status_history WHERE reservation_id = {reservation_id} ORDER BY id DESC LIMIT 1",
    ) == [("confirmed", "in_house", False, True)]
    audit = await rows(
        session_factory,
        "SELECT new_values::text FROM audit_logs WHERE action = 'reservation_checked_in'",
    )
    assert len(audit) == 1
    assert "IDMEX" not in audit[0][0]  # the number of the identification is not copied to the log
    assert [(event.name.value, event.entity_id, event.status) for event in publisher.events] == [
        ("reservation.changed", reservation_id, "in_house"),
        ("room.status_changed", rooms.first, "occupied"),
    ]
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    assert "check_in" not in detail.json()["allowed_actions"]


async def test_check_in_without_extra_people_and_balance_paid(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)

    response = await check_in(client, manager_headers, reservation_id)

    assert response.status_code == 200, response.text
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_charges") == 0
    assert await rows(
        session_factory,
        f"SELECT guests_count FROM reservation_rooms WHERE reservation_id = {reservation_id}",
    ) == [(2,)]


async def test_check_in_is_refused_with_balance_due_and_changes_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    publisher.events.clear()

    response = await check_in(client, manager_headers, reservation_id)

    assert response.status_code == 409
    assert response.json()["code"] == "balance_due"
    assert response.json()["details"]["balance_due"] == "1200.00"
    assert await status_of(session_factory, reservation_id) == "confirmed"
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_charges") == 0
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("available",),
        ("available",),
    ]
    assert publisher.events == []


async def test_the_extra_person_charge_must_be_covered_too(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)
    await settle_balance(client, manager_headers, reservation_id)

    response = await check_in(client, manager_headers, reservation_id, **people(room_ids, 3))

    assert response.status_code == 409
    assert response.json()["code"] == "balance_due"
    assert response.json()["details"]["balance_due"] == "450.00"
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_charges") == 0


async def test_a_payment_may_exceed_the_balance_only_by_the_quoted_extra_charge(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)
    guests = people(room_ids, 3)["rooms"]

    without = await pay(client, manager_headers, reservation_id, "1650.00")
    too_much = await pay(client, manager_headers, reservation_id, "1650.01", check_in_guests=guests)
    exact = await pay(client, manager_headers, reservation_id, "1650.00", check_in_guests=guests)

    assert without.status_code == 422
    assert too_much.status_code == 422
    assert exact.status_code == 201


async def test_the_arrival_defaults_to_now_and_may_be_earlier_but_never_future(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    clock: FakeClock,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)

    future = await check_in(
        client, manager_headers, reservation_id, arrived_at="2026-01-01T08:30:00Z"
    )
    naive = await check_in(
        client, manager_headers, reservation_id, arrived_at="2026-01-01T07:00:00"
    )
    before_the_day = await check_in(
        client, manager_headers, reservation_id, arrived_at="2025-12-31T07:00:00Z"
    )
    earlier = await check_in(
        client, manager_headers, reservation_id, arrived_at="2026-01-01T00:30:00-06:00"
    )

    assert future.status_code == 422
    assert "arrived_at" in future.text
    assert naive.status_code == 422
    assert before_the_day.status_code == 422
    assert earlier.status_code == 200, earlier.text
    assert earlier.json()["arrived_at"].startswith("2026-01-01T06:30:00")


async def test_the_identification_is_required_and_validated(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    url = check_in_url(reservation_id)

    blank = await client.post(
        url, json={"id_document_type": "ine", "id_document_number": "   "}, headers=manager_headers
    )
    long = await client.post(
        url,
        json={"id_document_type": "ine", "id_document_number": "9" * 41},
        headers=manager_headers,
    )
    unknown = await client.post(
        url, json={"id_document_type": "otra", "id_document_number": "1"}, headers=manager_headers
    )
    missing = await client.post(url, json={}, headers=manager_headers)

    assert blank.status_code == 422
    assert "Captura el número de identificación" in blank.text
    assert long.status_code == 422
    assert unknown.status_code == 422
    assert missing.status_code == 422
    assert await status_of(session_factory, reservation_id) == "confirmed"


@pytest.mark.parametrize(
    "target", ["pending_deposit", "in_house", "completed", "cancelled", "no_show"]
)
async def test_only_confirmed_reservations_check_in(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    target: str,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    await execute(
        session_factory,
        f"UPDATE reservations SET status = '{target}', "
        f"cancellation_type = {'CAST(' + chr(39) + 'guest_request' + chr(39) + ' AS cancellation_type)' if target == 'cancelled' else 'NULL'} "
        f"WHERE id = {reservation_id}",
    )

    response = await check_in(client, manager_headers, reservation_id)
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "check_in_not_allowed"
    assert "check_in" not in detail.json()["allowed_actions"]


async def test_check_in_before_the_check_in_day_is_refused_and_not_offered(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await execute(
        session_factory,
        "UPDATE reservation_rooms SET check_in_date = '2026-01-02', check_out_date = '2026-01-05' "
        f"WHERE reservation_id = {reservation_id}",
    )
    await settle_balance(client, manager_headers, reservation_id)

    response = await check_in(client, manager_headers, reservation_id)
    quoted = await quote(client, manager_headers, reservation_id, {"rooms": []})
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)

    assert response.status_code == 409
    assert response.json()["code"] == "check_in_too_early"
    assert quoted.status_code == 409
    assert "check_in" not in detail.json()["allowed_actions"]


async def test_the_check_in_day_is_the_one_of_the_hotel_time_zone(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    clock: FakeClock,
):
    # The clock is 2026-01-01 08:00 UTC: January 1 in Mexico City, December 31 in Honolulu.
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    await execute(session_factory, "UPDATE hotel_settings SET timezone = 'Pacific/Honolulu'")

    in_honolulu = await check_in(client, manager_headers, reservation_id)
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)

    assert in_honolulu.status_code == 409
    assert in_honolulu.json()["code"] == "check_in_too_early"
    assert "check_in" not in detail.json()["allowed_actions"]

    # Honolulu is UTC-10: at 11:00 UTC it is 01:00 of January 1 there.
    clock.advance(timedelta(hours=3))
    headers = bearer(await login(client, "gerente@hotel.mx"))
    assert (await check_in(client, headers, reservation_id)).status_code == 200


async def test_a_payment_and_a_check_in_at_the_same_time_are_applied_one_after_the_other(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id, "1000.00")

    payment, checking_in = await asyncio.gather(
        pay(client, manager_headers, reservation_id, "200.00"),
        check_in(client, manager_headers, reservation_id),
    )

    # Either the payment went first and the check-in saw the balance covered, or the check-in found it open.
    assert payment.status_code == 201
    assert checking_in.status_code in (200, 409)
    status = await status_of(session_factory, reservation_id)
    assert status == ("in_house" if checking_in.status_code == 200 else "confirmed")
    assert (
        await scalar(session_factory, "SELECT count(*) FROM payments WHERE concept = 'balance'")
        == 2
    )


async def test_two_check_ins_at_the_same_time_leave_one_history_entry(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)

    first, second = await asyncio.gather(
        check_in(client, manager_headers, reservation_id),
        check_in(client, manager_headers, reservation_id),
    )

    assert sorted([first.status_code, second.status_code]) == [200, 409]
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM reservation_status_history "
            f"WHERE reservation_id = {reservation_id} AND to_status = 'in_house'",
        )
        == 1
    )


async def test_rolling_back_from_in_house_frees_the_rooms_and_checking_in_again_does_not_charge_twice(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    room_ids = await reservation_room_ids(client, manager_headers, reservation_id)
    guests = people(room_ids, 3)
    await pay(client, manager_headers, reservation_id, "1650.00", check_in_guests=guests["rooms"])
    assert (await check_in(client, manager_headers, reservation_id, **guests)).status_code == 200
    await execute(
        session_factory, f"UPDATE rooms SET status = 'out_of_service' WHERE id = {rooms.second}"
    )

    rollback = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/regresar-estado",
        json={"to_status": "confirmed", "reason": "Check-in por error", "confirmed": True},
        headers=manager_headers,
    )

    assert rollback.status_code == 200, rollback.text
    assert await status_of(session_factory, reservation_id) == "confirmed"
    assert (
        await scalar(
            session_factory,
            f"SELECT actual_check_in_at FROM reservations WHERE id = {reservation_id}",
        )
        is None
    )
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("available",),
        ("out_of_service",),
    ]
    again = await quote(client, manager_headers, reservation_id, guests)
    assert Decimal(again.json()["additional_charge_total"]) == 0
    assert Decimal(again.json()["balance_due"]) == 0


async def test_housekeeping_cannot_and_receptionists_can(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    location = await create_location("Sucursal Sur")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))

    for url in (check_in_url(reservation_id), f"{check_in_url(reservation_id)}/cotizar"):
        body = ID_DOCUMENT | {"rooms": []}
        assert (await client.post(url, json=body, headers=housekeeping)).status_code == 403
        assert (await client.post(url, json=body)).status_code == 401
    assert (await check_in(client, receptionist, reservation_id)).status_code == 200


async def test_another_hotel_cannot_check_in_or_quote(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    two_hotels: TwoHotels,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    other = bearer_header(two_hotels.a.manager.token)

    assert (await check_in(client, other, reservation_id)).status_code == 404
    assert (await quote(client, other, reservation_id, {"rooms": []})).status_code == 404
    assert await status_of(session_factory, reservation_id) == "confirmed"


async def test_a_missing_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await check_in(client, manager_headers, 999999)).status_code == 404


# --- Rooms out of service ---


async def test_a_room_out_of_service_refuses_the_check_in_and_the_quote_says_so(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    publisher: RecordingPublisher,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    await execute(
        session_factory, f"UPDATE rooms SET status = 'out_of_service' WHERE id = {rooms.first}"
    )

    publisher.events.clear()

    quoted = await quote(client, manager_headers, reservation_id, {"rooms": []})
    response = await check_in(client, manager_headers, reservation_id)

    assert quoted.status_code == 200
    assert quoted.json()["out_of_service_room_codes"] == ["101"]
    assert quoted.json()["rooms"][0]["is_out_of_service"] is True
    assert "101" in quoted.json()["blocking_message"]
    assert response.status_code == 409
    assert response.json()["code"] == "room_out_of_service"
    assert "La habitación 101 está fuera de servicio" in response.json()["message"]
    assert await status_of(session_factory, reservation_id) == "confirmed"
    assert await rows(session_factory, "SELECT status::text FROM rooms ORDER BY id") == [
        ("out_of_service",),
        ("available",),
    ]
    assert publisher.events == []


@pytest.mark.parametrize("room_status", ["dirty", "cleaning"])
async def test_dirty_and_cleaning_rooms_may_be_occupied(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    room_status: str,
):
    reservation_id = await confirmed_today(client, manager_headers, session_factory, rooms.first)
    await settle_balance(client, manager_headers, reservation_id)
    await execute(
        session_factory, f"UPDATE rooms SET status = '{room_status}' WHERE id = {rooms.first}"
    )

    quoted = await quote(client, manager_headers, reservation_id, {"rooms": []})
    response = await check_in(client, manager_headers, reservation_id)

    assert quoted.json()["out_of_service_room_codes"] == []
    assert quoted.json()["blocking_message"] is None
    assert response.status_code == 200, response.text
    assert (
        await scalar(session_factory, f"SELECT status::text FROM rooms WHERE id = {rooms.first}")
        == "occupied"
    )
