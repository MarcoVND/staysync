"""HU-15: POST /api/reservaciones/{id}/cotizar-cambio and PATCH /api/reservaciones/{id}."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import (
    CreateLocation,
    CreateRoom,
    CreateRoomType,
    CreateUser,
    Rooms,
    bearer,
    login,
)
from tests.integration.reservations_helpers import NEW_GUEST, create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header

RESERVATIONS_URL = "/api/reservaciones"
SHIFTS_URL = "/api/caja/turnos"
# The original stay (March 10 to 13) is three nights of 800 in a double room: 2400, deposit 1200.
STAY = {"check_in": "2026-03-10", "check_out": "2026-03-13"}
Reserve = Callable[..., Awaitable[int]]


def change_body(*room_ids: int, guests: int = 2, **stay: str) -> dict[str, object]:
    return {
        **(STAY | stay),
        "rooms": [{"room_id": room_id, "guests": guests} for room_id in room_ids],
    }


async def quote_change(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    *room_ids: int,
    guests: int = 2,
    **stay: str,
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/cotizar-cambio",
        json=change_body(*room_ids, guests=guests, **stay),
        headers=headers,
    )


async def modify(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    *room_ids: int,
    guests: int = 2,
    **stay: str,
) -> httpx.Response:
    return await client.patch(
        f"{RESERVATIONS_URL}/{reservation_id}",
        json=change_body(*room_ids, guests=guests, **stay),
        headers=headers,
    )


async def book(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, **changes: object
) -> int:
    response = await create_reservation(client, headers, *room_ids, **changes)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def rows(session_factory: async_sessionmaker[AsyncSession], sql: str) -> list[tuple]:
    async with session_factory() as session:
        return [tuple(row) for row in (await session.execute(text(sql))).all()]


async def scalar(session_factory: async_sessionmaker[AsyncSession], sql: str) -> object:
    return (await rows(session_factory, sql))[0][0]


async def stay_rows(
    session_factory: async_sessionmaker[AsyncSession], reservation_id: int
) -> list[tuple]:
    return await rows(
        session_factory,
        "SELECT room_id, check_in_date, check_out_date, guests_count, released_at "
        f"FROM reservation_rooms WHERE reservation_id = {reservation_id} ORDER BY room_id",
    )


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
) -> None:
    response = await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/pagos",
        json={
            "concept": "deposit",
            "lines": [{"method": "cash", "amount": amount, "amount_received": amount}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


# --- Quote of the change ---


async def test_the_quote_compares_the_current_stay_with_the_new_one_and_saves_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    before = await stay_rows(session_factory, reservation_id)

    response = await quote_change(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-14"
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["previous_total"], body["new_total"], body["difference"]) == (
        "2400.00",
        "3200.00",
        "800.00",
    )
    assert (body["previous_deposit_required"], body["new_deposit_required"]) == (
        "1200.00",
        "1600.00",
    )
    assert (body["paid_total"], body["deposit_shortfall"]) == ("0.00", "1600.00")
    assert body["nights"] == 4
    assert [room["code"] for room in body["rooms"]] == ["101"]
    assert await stay_rows(session_factory, reservation_id) == before
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_the_quote_shows_a_lower_total_as_a_negative_difference(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await quote_change(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-12"
    )

    assert (response.json()["new_total"], response.json()["difference"]) == ("1600.00", "-800.00")


async def test_the_quote_warns_about_a_room_taken_by_another_reservation(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, reserve: Reserve
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await reserve(rooms.second, (date(2026, 3, 12), date(2026, 3, 14)))

    response = await quote_change(client, manager_headers, reservation_id, rooms.second)

    assert response.status_code == 409
    assert response.json()["code"] == "room_not_available"
    assert response.json()["details"] == {"room_ids": [rooms.second]}


async def test_the_availability_can_ignore_the_reservation_being_changed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)

    async def free_codes(**params: object) -> list[str]:
        response = await client.get(
            "/api/disponibilidad", params=STAY | params, headers=manager_headers
        )
        assert response.status_code == 200, response.text
        return [room["code"] for room in response.json()["rooms"]]

    assert await free_codes() == ["102"]
    assert await free_codes(exclude_reservation_id=reservation_id) == ["101", "102"]


# --- Applying the change ---


async def test_the_dates_change_with_new_nights_the_same_status_and_the_history_untouched(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(
        client,
        manager_headers,
        reservation_id,
        rooms.first,
        check_in="2026-03-11",
        check_out="2026-03-15",
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["new_total"], body["difference"]) == (
        "pending_deposit",
        "3200.00",
        "800.00",
    )
    assert await stay_rows(session_factory, reservation_id) == [
        (rooms.first, date(2026, 3, 11), date(2026, 3, 15), 2, None)
    ]
    assert await rows(
        session_factory,
        "SELECT n.night_date, n.room_rate FROM reservation_room_nights n ORDER BY n.night_date",
    ) == [(date(2026, 3, day), 800) for day in (11, 12, 13, 14)]
    detail = (
        await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    ).json()
    assert detail["account"]["lodging_total"] == "3200.00"
    assert detail["account"]["deposit_required"] == "1600.00"
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_status_history") == 1


async def test_the_same_room_can_move_to_dates_that_overlap_its_own_old_ones(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)

    quoted = await quote_change(
        client,
        manager_headers,
        reservation_id,
        rooms.first,
        check_in="2026-03-12",
        check_out="2026-03-14",
    )
    applied = await modify(
        client,
        manager_headers,
        reservation_id,
        rooms.first,
        check_in="2026-03-12",
        check_out="2026-03-14",
    )

    assert (quoted.status_code, applied.status_code) == (200, 200), applied.text


async def test_another_room_replaces_the_old_one_and_the_old_one_is_free_again(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(client, manager_headers, reservation_id, rooms.second)

    assert response.status_code == 200, response.text
    assert [row[0] for row in await stay_rows(session_factory, reservation_id)] == [rooms.second]
    assert (await create_reservation(client, manager_headers, rooms.first)).status_code == 201
    assert (await create_reservation(client, manager_headers, rooms.second)).status_code == 409


async def test_a_room_can_be_added_and_the_people_changed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(
        client, manager_headers, reservation_id, rooms.first, rooms.second, guests=3
    )

    assert response.status_code == 200, response.text
    assert response.json()["new_total"] == "4800.00"
    assert [(row[0], row[3]) for row in await stay_rows(session_factory, reservation_id)] == [
        (rooms.first, 3),
        (rooms.second, 3),
    ]


async def test_only_the_people_can_change_with_the_same_total(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(client, manager_headers, reservation_id, rooms.first, guests=4)

    assert response.status_code == 200, response.text
    assert (response.json()["difference"], response.json()["nights"]) == ("0.00", 3)
    assert (await stay_rows(session_factory, reservation_id))[0][3] == 4


async def test_the_nights_are_regenerated_with_the_current_rates_and_the_percentage_is_kept(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE room_types SET base_price = 1000"))
        await session.execute(text("UPDATE hotel_settings SET deposit_percentage = 30"))

    response = await modify(client, manager_headers, reservation_id, rooms.first)

    assert response.status_code == 200, response.text
    assert response.json()["new_total"] == "3000.00"
    assert response.json()["new_deposit_required"] == "1500.00"  # still 50 %, not today's 30 %
    assert await scalar(session_factory, "SELECT deposit_percentage FROM reservations") == 50


async def test_the_payments_are_kept_and_a_confirmed_reservation_stays_confirmed_with_the_shortfall(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    payments = await rows(session_factory, "SELECT id, receipt_number FROM payments")

    response = await modify(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-14"
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["paid_total"], body["new_deposit_required"]) == (
        "confirmed",
        "1200.00",
        "1600.00",
    )
    assert body["deposit_shortfall"] == "400.00"
    assert await rows(session_factory, "SELECT id, receipt_number FROM payments") == payments
    account = (
        await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=manager_headers)
    ).json()["account"]
    assert (account["paid_total"], account["balance_due"]) == ("1200.00", "2000.00")


async def test_a_pending_reservation_whose_deposit_is_now_covered_is_confirmed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "600")  # the deposit is 1200: still pending
    assert await scalar(session_factory, "SELECT status FROM reservations") == "pending_deposit"

    response = await modify(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-11"
    )  # one night: 800, deposit 400

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "confirmed"
    row = (await rows(session_factory, "SELECT status, hold_expires_at FROM reservations"))[0]
    assert row == ("confirmed", None)
    assert (
        await scalar(session_factory, "SELECT confirmed_at IS NOT NULL FROM reservations") is True
    )
    assert await rows(
        session_factory,
        "SELECT from_status, to_status FROM reservation_status_history ORDER BY id",
    ) == [(None, "pending_deposit"), ("pending_deposit", "confirmed")]
    queued = await rows(session_factory, "SELECT type FROM email_notifications")
    assert sorted(kind for (kind,) in queued) == ["reservation_changed", "reservation_confirmed"]


async def test_a_reservation_confirmed_by_the_change_queues_no_email_without_guest_email(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(
        client, manager_headers, rooms.first, guest=NEW_GUEST | {"email": None}
    )
    await pay(client, manager_headers, reservation_id, "600")

    response = await modify(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-11"
    )

    assert response.json()["status"] == "confirmed"
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_a_total_below_what_is_paid_is_a_422_and_nothing_changes(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    before = await stay_rows(session_factory, reservation_id)

    quoted = await quote_change(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-11"
    )
    applied = await modify(
        client, manager_headers, reservation_id, rooms.first, check_out="2026-03-11"
    )

    for response in (quoted, applied):
        assert response.status_code == 422
        assert response.json()["code"] == "total_below_paid"
        assert "reembolsos" in response.json()["message"]
    assert await stay_rows(session_factory, reservation_id) == before


async def test_the_start_cannot_be_before_today_in_the_time_zone_of_the_hotel(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(
        client,
        manager_headers,
        reservation_id,
        rooms.first,
        check_in="2025-12-31",
        check_out="2026-01-02",
    )

    assert response.status_code == 422
    assert "check_in" in response.json()["details"]


@pytest.mark.parametrize("status", ["in_house", "completed", "cancelled", "no_show"])
async def test_a_status_that_does_not_allow_it_is_a_409(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    status: str,
):
    reservation_id = await reserve(rooms.first, (date(2026, 3, 10), date(2026, 3, 13)), status)

    quoted = await quote_change(client, manager_headers, reservation_id, rooms.first)
    applied = await modify(client, manager_headers, reservation_id, rooms.first)

    for response in (quoted, applied):
        assert response.status_code == 409
        assert response.json()["code"] == "reservation_not_modifiable"


async def test_a_confirmed_reservation_can_be_modified(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, reserve: Reserve
):
    reservation_id = await reserve(rooms.first, (date(2026, 3, 10), date(2026, 3, 13)))

    response = await modify(client, manager_headers, reservation_id, rooms.second)

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "confirmed"


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    assert (await modify(client, manager_headers, 999, rooms.first)).status_code == 404
    assert (await quote_change(client, manager_headers, 999, rooms.first)).status_code == 404


# --- Conflicts ---


async def test_a_room_taken_by_another_reservation_is_a_409_and_the_stay_is_untouched(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)
    await reserve(rooms.second, (date(2026, 3, 12), date(2026, 3, 14)))
    before = await stay_rows(session_factory, reservation_id)

    response = await modify(client, manager_headers, reservation_id, rooms.second)

    assert response.status_code == 409
    assert response.json()["code"] == "room_not_available"
    assert await stay_rows(session_factory, reservation_id) == before
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_room_nights") == 3
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_two_reservations_changing_to_the_same_free_room_leave_only_one(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    create_room: CreateRoom,
    create_location: CreateLocation,
    session_factory: async_sessionmaker[AsyncSession],
):
    third = await create_room(await create_location("Torre"), rooms.type_id, "301")
    first = await book(client, manager_headers, rooms.first)
    second = await book(
        client, manager_headers, rooms.second, guest=NEW_GUEST | {"full_name": "Otra"}
    )

    responses = await asyncio.gather(
        modify(client, manager_headers, first, third),
        modify(client, manager_headers, second, third),
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert (
        await scalar(
            session_factory, f"SELECT count(*) FROM reservation_rooms WHERE room_id = {third}"
        )
        == 1
    )
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_rooms") == 2


async def test_a_change_and_a_creation_racing_for_the_same_room_leave_only_one(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    create_room: CreateRoom,
    create_location: CreateLocation,
    session_factory: async_sessionmaker[AsyncSession],
):
    third = await create_room(await create_location("Torre"), rooms.type_id, "301")
    reservation_id = await book(client, manager_headers, rooms.first)

    responses = await asyncio.gather(
        modify(client, manager_headers, reservation_id, third),
        create_reservation(client, manager_headers, third, guest=NEW_GUEST | {"full_name": "Otro"}),
    )

    assert {response.status_code for response in responses} in ({200, 409}, {201, 409})
    assert (
        await scalar(
            session_factory, f"SELECT count(*) FROM reservation_rooms WHERE room_id = {third}"
        )
        == 1
    )


async def test_two_simultaneous_changes_of_the_same_reservation_are_applied_one_after_the_other(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    responses = await asyncio.gather(
        modify(client, manager_headers, reservation_id, rooms.first, check_out="2026-03-14"),
        modify(client, manager_headers, reservation_id, rooms.first, check_out="2026-03-15"),
    )

    assert [response.status_code for response in responses] == [200, 200]
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_rooms") == 1
    nights = await scalar(session_factory, "SELECT count(*) FROM reservation_room_nights")
    assert nights in (4, 5)


# --- Email and audit ---


async def test_the_guest_with_an_email_gets_the_change_queued_with_a_summary(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    response = await modify(
        client, manager_headers, reservation_id, rooms.second, check_out="2026-03-14"
    )

    assert response.json()["guest_notified"] is True
    email = (
        await rows(
            session_factory,
            "SELECT type, recipient_email, status, reservation_id, "
            "template_data->>'change_summary', template_data->>'total' FROM email_notifications",
        )
    )[0]
    assert email[:4] == ("reservation_changed", NEW_GUEST["email"], "queued", reservation_id)
    assert "Habitaciones: 102" in email[4]
    assert "14 de marzo de 2026" in email[4]
    assert "$3,200.00" in email[4]
    assert email[5] == "$3,200.00"  # the snapshot already has the new total


async def test_a_guest_without_an_email_gets_nothing_and_the_response_says_so(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(
        client, manager_headers, rooms.first, guest=NEW_GUEST | {"email": None}
    )

    response = await modify(client, manager_headers, reservation_id, rooms.second)

    assert response.status_code == 200
    assert response.json()["guest_notified"] is False
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_the_change_is_recorded_in_the_audit_log_with_before_and_after(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(client, manager_headers, rooms.first)

    await modify(client, manager_headers, reservation_id, rooms.second, check_out="2026-03-14")

    entry = (
        await rows(
            session_factory,
            "SELECT user_id, entity_type, entity_id, old_values::text, new_values::text "
            "FROM audit_logs WHERE action = 'reservation_modified'",
        )
    )[0]
    assert entry[1:3] == ("reservation", reservation_id)
    assert entry[0] is not None
    assert '"room": "101"' in entry[3] and '"check_out": "2026-03-13"' in entry[3]
    assert '"room": "102"' in entry[4] and '"check_out": "2026-03-14"' in entry[4]
    assert "2400" in entry[3] and "3200" in entry[4]


# --- Permissions and isolation ---


async def test_receptionists_can_modify_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    create_user: CreateUser,
    create_location: CreateLocation,
):
    reservation_id = await book(client, manager_headers, rooms.first)
    location = await create_location("Torre")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await modify(client, housekeeping, reservation_id, rooms.second)).status_code == 403
    assert (
        await quote_change(client, housekeeping, reservation_id, rooms.second)
    ).status_code == 403
    assert (await modify(client, {}, reservation_id, rooms.second)).status_code == 401
    assert (
        await quote_change(client, receptionist, reservation_id, rooms.second)
    ).status_code == 200
    assert (await modify(client, receptionist, reservation_id, rooms.second)).status_code == 200


async def test_a_reservation_of_another_hotel_is_a_404(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: async_sessionmaker[AsyncSession],
):
    foreign = bearer_header(two_hotels.b.manager.token)
    room_type = await create_room_type("Doble", hotel=two_hotels.b.hotel_id)
    room = await create_room(
        two_hotels.b.location_id, room_type, "101", hotel=two_hotels.b.hotel_id
    )
    reservation_id = await book(client, foreign, room)
    own = bearer_header(two_hotels.a.manager.token)
    own_type = await create_room_type("Doble", hotel=two_hotels.a.hotel_id)
    own_room = await create_room(
        two_hotels.a.location_id, own_type, "101", hotel=two_hotels.a.hotel_id
    )

    quoted = await quote_change(client, own, reservation_id, own_room)
    applied = await modify(client, own, reservation_id, own_room)

    assert (quoted.status_code, applied.status_code) == (404, 404)
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0
