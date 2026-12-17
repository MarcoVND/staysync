"""HU-16: POST /api/reservaciones/{id}/cancelar and /no-show."""

import asyncio
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateLocation,
    CreateUser,
    Rooms,
    bearer,
    login,
)
from tests.integration.reservations_helpers import NEW_GUEST, create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.unit.fakes import FakeClock

RESERVATIONS_URL = "/api/reservaciones"
SHIFTS_URL = "/api/caja/turnos"
# 3 nights of 800 in a double room: total 2400, deposit 1200. Check-in is 2026-03-10; the clock says 2026-01-01.
DEPOSIT = "1200.00"
Factory = async_sessionmaker[AsyncSession]


def cancel_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/cancelar"


def no_show_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/no-show"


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


async def book(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, **changes: object
) -> int:
    response = await create_reservation(client, headers, *room_ids, **changes)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def pay(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, amount: str = DEPOSIT
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/pagos",
        json={
            "concept": "deposit",
            "lines": [{"method": "cash", "amount": amount, "amount_received": amount}],
        },
        headers=headers,
    )


async def confirmed(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, **changes: object
) -> int:
    reservation_id = await book(client, headers, *room_ids, **changes)
    assert (await pay(client, headers, reservation_id)).status_code == 201
    return reservation_id


async def cancel(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, **body: object
) -> httpx.Response:
    return await client.post(
        cancel_url(reservation_id), json={"confirmed": True} | body, headers=headers
    )


async def mark_no_show(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int, confirmed: bool = True
) -> httpx.Response:
    return await client.post(
        no_show_url(reservation_id), json={"confirmed": confirmed}, headers=headers
    )


async def arrive_on(session_factory: Factory, reservation_id: int, day: str) -> None:
    """Moves the stay so that its check-in day is `day` (three nights)."""
    await execute(
        session_factory,
        f"UPDATE reservation_rooms SET check_in_date = '{day}', "
        f"check_out_date = date '{day}' + 3 WHERE reservation_id = {reservation_id}",
    )


async def status_of(session_factory: Factory, reservation_id: int) -> str:
    return str(
        await scalar(
            session_factory, f"SELECT status::text FROM reservations WHERE id = {reservation_id}"
        )
    )


# --- Cancel ---


@pytest.mark.parametrize("paid", [False, True])
async def test_cancelling_frees_the_rooms_keeps_the_payments_and_records_everything(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    paid: bool,
):
    reservation_id = (
        await confirmed(client, manager_headers, rooms.first)
        if paid
        else await book(client, manager_headers, rooms.first)
    )
    payments_before = await rows(session_factory, "SELECT id, concept::text FROM payments")

    response = await cancel(client, manager_headers, reservation_id, reason="  Cambió de planes ")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["guest_notified"] is True
    assert body["reservation"]["status"] == "cancelled"
    assert body["reservation"]["cancellation_type"] == "guest_request"
    assert body["reservation"]["allowed_actions"] == []
    assert await rows(
        session_factory,
        "SELECT status::text, cancellation_type::text, cancelled_at IS NOT NULL "
        f"FROM reservations WHERE id = {reservation_id}",
    ) == [("cancelled", "guest_request", True)]
    assert await rows(
        session_factory,
        f"SELECT released_at IS NOT NULL FROM reservation_rooms WHERE reservation_id = {reservation_id}",
    ) == [(True,)]
    assert await rows(session_factory, "SELECT id, concept::text FROM payments") == payments_before
    history = await rows(
        session_factory,
        "SELECT from_status::text, to_status::text, reason, changed_by IS NOT NULL, is_rollback "
        f"FROM reservation_status_history WHERE reservation_id = {reservation_id} ORDER BY id DESC LIMIT 1",
    )
    assert history == [
        ("confirmed" if paid else "pending_deposit", "cancelled", "Cambió de planes", True, False)
    ]
    audit = await rows(
        session_factory,
        "SELECT new_values->>'cancellation_type', new_values->>'reason' FROM audit_logs "
        "WHERE action = 'reservation_cancelled'",
    )
    assert audit == [("guest_request", "Cambió de planes")]


async def test_the_reason_is_optional(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await book(client, manager_headers, rooms.first)

    assert (await cancel(client, manager_headers, reservation_id)).status_code == 200

    assert (
        await scalar(
            session_factory,
            f"SELECT reason FROM reservation_status_history WHERE reservation_id = {reservation_id} "
            "AND to_status = 'cancelled'",
        )
        is None
    )


async def test_the_released_room_can_be_booked_by_another_reservation(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)
    other_guest = NEW_GUEST | {"full_name": "Otra Persona"}
    assert (
        await create_reservation(client, manager_headers, rooms.first, guest=other_guest)
    ).status_code == 409

    await cancel(client, manager_headers, reservation_id)

    assert (
        await create_reservation(client, manager_headers, rooms.first, guest=other_guest)
    ).status_code == 201


async def test_the_guest_gets_the_cancellation_email_with_the_stay_of_before(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed(client, manager_headers, rooms.first)

    await cancel(client, manager_headers, reservation_id)

    email = await rows(
        session_factory,
        "SELECT recipient_email, status::text, reservation_id, template_data->>'folio', "
        "template_data->>'amount_paid', template_data->>'rooms' "
        "FROM email_notifications WHERE type = 'reservation_cancelled'",
    )
    assert len(email) == 1
    assert email[0][:3] == (NEW_GUEST["email"], "queued", reservation_id)
    assert email[0][4] == "$1,200.00"
    assert "101" in str(email[0][5])  # the snapshot still has the rooms that were freed


async def test_a_guest_without_email_gets_nothing_and_the_response_says_so(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await book(
        client, manager_headers, rooms.first, guest=NEW_GUEST | {"email": None}
    )

    response = await cancel(client, manager_headers, reservation_id)

    assert response.status_code == 200
    assert response.json()["guest_notified"] is False
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_cancelled'",
        )
        == 0
    )


async def test_cancelling_needs_the_explicit_confirmation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await book(client, manager_headers, rooms.first)

    missing = await client.post(cancel_url(reservation_id), json={}, headers=manager_headers)
    refused = await cancel(client, manager_headers, reservation_id, confirmed=False)

    for response in (missing, refused):
        assert response.status_code == 422
        assert response.json()["details"]["confirmed"]
    assert await status_of(session_factory, reservation_id) == "pending_deposit"


async def test_a_reason_longer_than_the_column_is_refused(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await cancel(client, manager_headers, reservation_id, reason="x" * 256)

    assert response.status_code == 422
    assert response.json()["details"]["reason"]


@pytest.mark.parametrize("target", ["in_house", "completed", "cancelled", "no_show"])
async def test_the_other_statuses_cannot_be_cancelled(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
    target: str,
):
    reservation_id = await book(client, manager_headers, rooms.first)
    if target == "cancelled":
        await execute(
            session_factory,
            "UPDATE reservations SET status = 'cancelled', cancellation_type = 'guest_request' "
            f"WHERE id = {reservation_id}",
        )
    else:
        await execute(
            session_factory,
            f"UPDATE reservations SET status = '{target}' WHERE id = {reservation_id}",
        )

    response = await cancel(client, manager_headers, reservation_id)

    assert response.status_code == 409
    assert response.json()["code"] == "reservation_not_cancellable"
    assert await status_of(session_factory, reservation_id) == target
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_cancelled'",
        )
        == 0
    )


async def test_a_missing_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await cancel(client, manager_headers, 999)).status_code == 404
    assert (await mark_no_show(client, manager_headers, 999)).status_code == 404


async def test_a_cancelled_reservation_cannot_be_rolled_back_or_cancelled_twice(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await cancel(client, manager_headers, reservation_id)

    again = await cancel(client, manager_headers, reservation_id)
    rollback = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/regresar-estado",
        json={"to_status": "pending_deposit", "reason": "x", "confirmed": True},
        headers=manager_headers,
    )

    assert again.status_code == 409
    assert rollback.status_code == 409


# --- No-show ---


async def test_no_show_on_the_check_in_day_frees_the_rooms_without_email(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed(client, manager_headers, rooms.first)
    await arrive_on(session_factory, reservation_id, "2026-01-01")
    emails_before = await scalar(session_factory, "SELECT count(*) FROM email_notifications")
    payments_before = await scalar(session_factory, "SELECT count(*) FROM payments")

    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    assert "mark_no_show" in detail.json()["allowed_actions"]
    response = await mark_no_show(client, manager_headers, reservation_id)

    assert response.status_code == 200, response.text
    assert response.json()["reservation"]["status"] == "no_show"
    assert response.json()["guest_notified"] is False
    assert await rows(
        session_factory,
        "SELECT status::text, cancellation_type::text, cancelled_at FROM reservations "
        f"WHERE id = {reservation_id}",
    ) == [("no_show", None, None)]
    assert await rows(
        session_factory,
        f"SELECT released_at IS NOT NULL FROM reservation_rooms WHERE reservation_id = {reservation_id}",
    ) == [(True,)]
    assert await scalar(session_factory, "SELECT count(*) FROM payments") == payments_before
    assert (
        await scalar(session_factory, "SELECT count(*) FROM email_notifications") == emails_before
    )
    assert await rows(
        session_factory,
        "SELECT from_status::text, to_status::text, changed_by IS NOT NULL FROM reservation_status_history "
        f"WHERE reservation_id = {reservation_id} ORDER BY id DESC LIMIT 1",
    ) == [("confirmed", "no_show", True)]
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM audit_logs WHERE action = 'reservation_marked_no_show'",
        )
        == 1
    )
    # The room is free again.
    assert (
        await create_reservation(
            client,
            manager_headers,
            rooms.first,
            check_in="2026-01-01",
            check_out="2026-01-04",
            guest=NEW_GUEST | {"full_name": "Otra Persona"},
        )
    ).status_code == 201


async def test_no_show_before_the_check_in_day_is_refused_and_not_offered(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed(client, manager_headers, rooms.first)

    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    response = await mark_no_show(client, manager_headers, reservation_id)

    assert "mark_no_show" not in detail.json()["allowed_actions"]
    assert "cancel" in detail.json()["allowed_actions"]
    assert response.status_code == 409
    assert response.json()["code"] == "no_show_too_early"
    assert await status_of(session_factory, reservation_id) == "confirmed"


async def test_the_check_in_day_is_the_one_of_the_hotel_time_zone(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
    clock: FakeClock,
):
    # The clock is 2026-01-01 08:00 UTC: January 1 in UTC and Mexico City, December 31 in Honolulu.
    reservation_id = await confirmed(client, manager_headers, rooms.first)
    await arrive_on(session_factory, reservation_id, "2026-01-01")
    await execute(session_factory, "UPDATE hotel_settings SET timezone = 'Pacific/Honolulu'")

    in_honolulu = await mark_no_show(client, manager_headers, reservation_id)
    detail = await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)

    assert in_honolulu.status_code == 409
    assert in_honolulu.json()["code"] == "no_show_too_early"
    assert "mark_no_show" not in detail.json()["allowed_actions"]
    assert detail.json()["hotel_timezone"] == "Pacific/Honolulu"

    # Three hours later it is January 2 in Auckland (UTC+13) while it is still January 1 in UTC.
    await execute(session_factory, "UPDATE hotel_settings SET timezone = 'Pacific/Auckland'")
    await arrive_on(session_factory, reservation_id, "2026-01-02")
    clock.advance(timedelta(hours=3))
    headers = bearer(await login(client, "gerente@hotel.mx"))

    assert (await mark_no_show(client, headers, reservation_id)).status_code == 200


async def test_no_show_only_applies_to_confirmed_reservations(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await arrive_on(session_factory, reservation_id, "2026-01-01")

    response = await mark_no_show(client, manager_headers, reservation_id)

    assert response.status_code == 409
    assert response.json()["code"] == "no_show_not_allowed"
    assert await status_of(session_factory, reservation_id) == "pending_deposit"


async def test_no_show_needs_the_explicit_confirmation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await confirmed(client, manager_headers, rooms.first)
    await arrive_on(session_factory, reservation_id, "2026-01-01")

    response = await mark_no_show(client, manager_headers, reservation_id, confirmed=False)

    assert response.status_code == 422
    assert await status_of(session_factory, reservation_id) == "confirmed"


# --- Concurrency ---


async def test_a_payment_and_a_cancellation_at_the_same_time_are_applied_one_after_the_other(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: Factory,
):
    reservation_id = await book(client, manager_headers, rooms.first)

    payment, cancellation = await asyncio.gather(
        pay(client, manager_headers, reservation_id),
        cancel(client, manager_headers, reservation_id),
    )

    assert await status_of(session_factory, reservation_id) == "cancelled"
    assert cancellation.status_code == 200
    # Either the payment went first (kept, never refunded) or it found the reservation cancelled.
    assert payment.status_code in (201, 409, 422)
    payments = await scalar(session_factory, "SELECT count(*) FROM payments")
    assert payments == (1 if payment.status_code == 201 else 0)
    assert (
        await scalar(
            session_factory,
            f"SELECT count(*) FROM reservation_rooms WHERE reservation_id = {reservation_id} AND released_at IS NULL",
        )
        == 0
    )


async def test_two_cancellations_at_the_same_time_leave_one_history_entry(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
):
    reservation_id = await book(client, manager_headers, rooms.first)

    responses = await asyncio.gather(
        cancel(client, manager_headers, reservation_id),
        cancel(client, manager_headers, reservation_id),
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM reservation_status_history "
            f"WHERE reservation_id = {reservation_id} AND to_status = 'cancelled'",
        )
        == 1
    )
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_cancelled'",
        )
        == 1
    )


# --- Permissions and tenancy ---


async def test_receptionists_can_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    manager_headers: dict[str, str],
    rooms: Rooms,
):
    reservation_id = await book(client, manager_headers, rooms.first)
    location = await create_location("Sucursal Sur")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))

    for url in (cancel_url(reservation_id), no_show_url(reservation_id)):
        assert (
            await client.post(url, json={"confirmed": True}, headers=housekeeping)
        ).status_code == 403
        assert (await client.post(url, json={"confirmed": True})).status_code == 401
    assert (await cancel(client, receptionist, reservation_id)).status_code == 200


async def test_another_hotel_cannot_cancel_or_mark_no_show(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
    two_hotels: TwoHotels,
):
    reservation_id = await book(client, manager_headers, rooms.first)
    other = bearer_header(two_hotels.a.manager.token)

    assert (await cancel(client, other, reservation_id)).status_code == 404
    assert (await mark_no_show(client, other, reservation_id)).status_code == 404
    assert await status_of(session_factory, reservation_id) == "pending_deposit"
