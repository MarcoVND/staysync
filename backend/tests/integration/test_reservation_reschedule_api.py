"""HU-17: GET /vigencia, POST /cotizar-reprogramacion and POST /reprogramar of /api/reservaciones/{id}.

The fake clock is 2026-01-01 08:00 UTC (02:00 in Mexico City). Paying the deposit confirms the
reservation on that instant, and the policy of the hotel is 3 months: the deadline is 2026-04-01,
the last night allowed, so the latest check-out is 2026-04-02.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta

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
from tests.integration.reservations_helpers import NEW_GUEST
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_reservation_modify_api import (
    RESERVATIONS_URL,
    SHIFTS_URL,
    book,
    change_body,
    pay,
    rows,
    scalar,
    stay_rows,
)
from tests.unit.fakes import FakeClock

Reserve = Callable[..., Awaitable[int]]


async def vigencia(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int
) -> httpx.Response:
    return await client.get(f"{RESERVATIONS_URL}/{reservation_id}/vigencia", headers=headers)


async def quote_reschedule(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    *room_ids: int,
    **stay: str,
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/cotizar-reprogramacion",
        json=change_body(*room_ids, **stay),
        headers=headers,
    )


async def reschedule(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    *room_ids: int,
    **stay: str,
) -> httpx.Response:
    return await client.post(
        f"{RESERVATIONS_URL}/{reservation_id}/reprogramar",
        json=change_body(*room_ids, **stay),
        headers=headers,
    )


async def confirmed_at(session_factory: async_sessionmaker[AsyncSession], moment: str) -> None:
    """Moves the confirmation back in time (the token of the test only lives one hour of the fake clock)."""
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservations SET confirmed_at = :moment"),
            {"moment": moment},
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


@pytest.fixture
async def confirmed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, shift: int
) -> int:
    """March 10-13 in room 101 (2400), 1200 paid on 2026-01-01: «Confirmada»."""
    reservation_id = await book(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    return reservation_id


# --- Validity ---


async def test_the_validity_gives_the_deadline_counted_from_the_confirmation(
    client: httpx.AsyncClient, manager_headers: dict[str, str], confirmed: int
):
    response = await vigencia(client, manager_headers, confirmed)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["deadline"] == "2026-04-01"
    assert body["is_within_validity"] is True
    assert body["earliest_check_in"] == "2026-01-01"
    assert body["latest_check_out"] == "2026-04-02"
    assert datetime.fromisoformat(body["confirmed_at"]) == datetime(2026, 1, 1, 8, tzinfo=UTC)


async def test_the_deadline_counts_the_day_of_the_confirmation_in_the_time_zone_of_the_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    clock: FakeClock,
    session_factory: async_sessionmaker[AsyncSession],
):
    # 03:00 UTC is still December 31 in Mexico City.
    clock.advance(timedelta(hours=-5))
    reservation_id = await book(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "UPDATE hotel_settings SET reschedule_validity_value = 10, "
                "reschedule_validity_unit = 'day'"
            )
        )

    body = (await vigencia(client, manager_headers, reservation_id)).json()

    assert body["deadline"] == "2026-01-10"
    assert body["earliest_check_in"] == "2025-12-31"
    assert body["latest_check_out"] == "2026-01-11"


async def test_once_the_deadline_has_passed_the_validity_says_so(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    # Confirmed on 2025-10-01 (noon UTC): the deadline is 2026-01-01, today at the hotel.
    await confirmed_at(session_factory, datetime(2025, 10, 1, 12, tzinfo=UTC))
    on_the_deadline = (await vigencia(client, manager_headers, confirmed)).json()
    assert on_the_deadline["is_within_validity"] is True
    assert on_the_deadline["deadline"] == "2026-01-01"

    await confirmed_at(session_factory, datetime(2025, 9, 30, 12, tzinfo=UTC))
    body = (await vigencia(client, manager_headers, confirmed)).json()

    assert body["is_within_validity"] is False
    assert body["deadline"] == "2025-12-30"


@pytest.mark.parametrize(
    "status", ["pending_deposit", "in_house", "completed", "cancelled", "no_show"]
)
async def test_only_a_confirmed_reservation_has_a_validity(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    status: str,
):
    reservation_id = await reserve(rooms.first, (date(2026, 3, 10), date(2026, 3, 13)), status)

    responses = [
        await vigencia(client, manager_headers, reservation_id),
        await quote_reschedule(client, manager_headers, reservation_id, rooms.first),
        await reschedule(client, manager_headers, reservation_id, rooms.first),
    ]

    for response in responses:
        assert response.status_code == 409
        assert response.json()["code"] == "reservation_not_reschedulable"


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    assert (await vigencia(client, manager_headers, 999999)).status_code == 404
    assert (await reschedule(client, manager_headers, 999999, rooms.first)).status_code == 404


# --- Quote and rescheduling ---


async def test_the_quote_compares_the_totals_and_saves_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    before = await stay_rows(session_factory, confirmed)

    response = await quote_reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-24",
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["previous_total"], body["new_total"], body["difference"]) == (
        "2400.00",
        "3200.00",
        "800.00",
    )
    assert body["paid_total"] == "1200.00"
    assert await stay_rows(session_factory, confirmed) == before
    assert (
        await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 1
    )  # only the confirmation of the payment


async def test_the_reservation_moves_with_new_nights_and_keeps_its_payments_and_status(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    payments = await rows(session_factory, "SELECT id, receipt_number FROM payments")
    confirmations = await rows(session_factory, "SELECT type FROM email_notifications")

    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-24",
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["check_in"], body["check_out"], body["nights"]) == (
        "confirmed",
        "2026-03-20",
        "2026-03-24",
        4,
    )
    assert (body["new_total"], body["paid_total"], body["deposit_shortfall"]) == (
        "3200.00",
        "1200.00",
        "400.00",
    )
    assert await stay_rows(session_factory, confirmed) == [
        (rooms.first, date(2026, 3, 20), date(2026, 3, 24), 2, None)
    ]
    assert await rows(
        session_factory, "SELECT night_date, room_rate FROM reservation_room_nights ORDER BY 1"
    ) == [(date(2026, 3, 20 + day), 800) for day in range(4)]
    assert await rows(session_factory, "SELECT id, receipt_number FROM payments") == payments
    assert await scalar(session_factory, "SELECT confirmed_at FROM reservations") == datetime(
        2026, 1, 1, 8, tzinfo=UTC
    )
    account = (await client.get(f"{RESERVATIONS_URL}/{confirmed}", headers=manager_headers)).json()[
        "account"
    ]
    assert (account["paid_total"], account["balance_due"]) == ("1200.00", "2000.00")
    assert len(confirmations) == 1  # the confirmation of the payment; see the email test below


async def test_the_last_night_may_be_the_deadline_but_not_a_day_later(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    too_late = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-30",
        check_out="2026-04-03",
    )
    assert too_late.status_code == 422
    assert too_late.json()["code"] == "outside_validity"
    assert too_late.json()["details"] == {
        "deadline": "2026-04-01",
        "earliest_check_in": "2026-01-01",
        "latest_check_out": "2026-04-02",
    }
    assert "vigencia" in too_late.json()["message"]
    assert (await stay_rows(session_factory, confirmed))[0][1] == date(2026, 3, 10)

    allowed = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-30",
        check_out="2026-04-02",
    )
    assert allowed.status_code == 200, allowed.text


async def test_dates_outside_the_validity_are_refused_by_the_quote_too(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, confirmed: int
):
    response = await quote_reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-06-10",
        check_out="2026-06-12",
    )

    assert response.status_code == 422
    assert response.json()["code"] == "outside_validity"


async def test_the_start_cannot_be_before_today(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, confirmed: int
):
    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2025-12-31",
        check_out="2026-01-02",
    )

    assert response.status_code == 422
    assert response.json()["code"] == "outside_validity"


async def test_after_the_deadline_nothing_can_be_rescheduled(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await confirmed_at(session_factory, datetime(2025, 9, 1, 12, tzinfo=UTC))  # deadline 2025-12-01
    before = await stay_rows(session_factory, confirmed)

    quoted = await quote_reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-22",
    )
    applied = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-22",
    )

    for response in (quoted, applied):
        assert response.status_code == 422
        assert response.json()["code"] == "outside_validity"
        assert "terminó el 1 de diciembre de 2025" in response.json()["message"]
    assert await stay_rows(session_factory, confirmed) == before
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_rescheduled'",
        )
        == 0
    )


async def test_a_total_below_what_is_paid_is_a_422_and_nothing_changes(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    before = await stay_rows(session_factory, confirmed)

    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-21",
    )

    assert response.status_code == 422
    assert response.json()["code"] == "total_below_paid"
    assert await stay_rows(session_factory, confirmed) == before
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM audit_logs WHERE action = 'reservation_rescheduled'",
        )
        == 0
    )


async def test_another_free_room_can_take_the_new_dates(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.second,
        check_in="2026-03-20",
        check_out="2026-03-23",
    )

    assert response.status_code == 200, response.text
    assert await stay_rows(session_factory, confirmed) == [
        (rooms.second, date(2026, 3, 20), date(2026, 3, 23), 2, None)
    ]


async def test_a_room_taken_on_the_new_dates_is_a_409_and_the_stay_is_untouched(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    reserve: Reserve,
    session_factory: async_sessionmaker[AsyncSession],
):
    await reserve(rooms.first, (date(2026, 3, 20), date(2026, 3, 25)))
    before = await stay_rows(session_factory, confirmed)

    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-22",
        check_out="2026-03-24",
    )

    assert response.status_code == 409
    assert response.json()["code"] == "room_not_available"
    assert await stay_rows(session_factory, confirmed) == before
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_rescheduled'",
        )
        == 0
    )


async def test_two_simultaneous_reschedules_of_the_same_reservation_apply_one_after_the_other(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    responses = await asyncio.gather(
        reschedule(
            client,
            manager_headers,
            confirmed,
            rooms.first,
            check_in="2026-03-20",
            check_out="2026-03-23",
        ),
        reschedule(
            client,
            manager_headers,
            confirmed,
            rooms.first,
            check_in="2026-03-21",
            check_out="2026-03-24",
        ),
    )

    assert [response.status_code for response in responses] == [200, 200]
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_rooms") == 1
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_room_nights") == 3


async def test_two_reservations_rescheduling_to_the_same_room_and_dates_leave_only_one(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    other = await book(client, manager_headers, rooms.second)
    await pay(client, manager_headers, other, "1200")

    responses = await asyncio.gather(
        reschedule(
            client,
            manager_headers,
            confirmed,
            rooms.first,
            check_in="2026-03-20",
            check_out="2026-03-23",
        ),
        reschedule(
            client,
            manager_headers,
            other,
            rooms.first,
            check_in="2026-03-20",
            check_out="2026-03-23",
        ),
    )

    assert sorted(response.status_code for response in responses) == [200, 409]
    assert (
        await scalar(
            session_factory,
            f"SELECT count(*) FROM reservation_rooms WHERE room_id = {rooms.first} "
            "AND check_in_date = '2026-03-20'",
        )
        == 1
    )


async def test_extra_charges_tied_to_the_rooms_make_it_a_409_instead_of_a_server_error(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    """A «Confirmada» reservation has no charges: this documents what would happen if it had one."""
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO reservation_charges (hotel_id, reservation_id, reservation_room_id, "
                "description, quantity, unit_amount, created_by) "
                "SELECT r.hotel_id, r.id, rr.id, 'Minibar', 1, 50, r.created_by "
                "FROM reservations r JOIN reservation_rooms rr ON rr.reservation_id = r.id"
            )
        )
    before = await stay_rows(session_factory, confirmed)

    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-23",
    )

    assert response.status_code == 409
    assert response.json()["code"] == "stay_has_linked_records"
    assert await stay_rows(session_factory, confirmed) == before


# --- Email and audit ---


async def test_the_guest_gets_the_new_reservation_with_the_previous_dates(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-23",
    )

    assert response.json()["guest_notified"] is True
    email = (
        await rows(
            session_factory,
            "SELECT type, recipient_email, status, reservation_id, "
            "template_data->>'previous_check_in_date', template_data->>'previous_check_out_date', "
            "template_data->>'check_in_date', template_data->>'check_out_date' "
            "FROM email_notifications WHERE type = 'reservation_rescheduled'",
        )
    )[0]
    assert email[:4] == ("reservation_rescheduled", NEW_GUEST["email"], "queued", confirmed)
    assert email[4:6] == ("10 de marzo de 2026", "13 de marzo de 2026")
    assert email[6:] == ("20 de marzo de 2026", "23 de marzo de 2026")
    assert (
        await scalar(
            session_factory,
            "SELECT count(*) FROM email_notifications WHERE type = 'reservation_changed'",
        )
        == 0
    )


async def test_a_guest_without_an_email_gets_nothing_and_the_response_says_so(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await book(
        client, manager_headers, rooms.first, guest=NEW_GUEST | {"email": None}
    )
    await pay(client, manager_headers, reservation_id, "1200")

    response = await reschedule(
        client,
        manager_headers,
        reservation_id,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-23",
    )

    assert response.status_code == 200
    assert response.json()["guest_notified"] is False
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_the_rescheduling_is_recorded_in_the_audit_log_with_both_stays(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    confirmed: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await reschedule(
        client,
        manager_headers,
        confirmed,
        rooms.first,
        check_in="2026-03-20",
        check_out="2026-03-24",
    )

    entry = (
        await rows(
            session_factory,
            "SELECT user_id, entity_type, entity_id, old_values::text, new_values::text "
            "FROM audit_logs WHERE action = 'reservation_rescheduled'",
        )
    )[0]
    assert entry[1:3] == ("reservation", confirmed)
    assert entry[0] is not None
    assert '"check_in": "2026-03-10"' in entry[3] and '"check_out": "2026-03-13"' in entry[3]
    assert '"check_in": "2026-03-20"' in entry[4] and '"check_out": "2026-03-24"' in entry[4]
    assert "2400" in entry[3] and "3200" in entry[4]


# --- Permissions and isolation ---


async def test_receptionists_can_reschedule_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    rooms: Rooms,
    confirmed: int,
    create_user: CreateUser,
    create_location: CreateLocation,
):
    location = await create_location("Torre")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await vigencia(client, housekeeping, confirmed)).status_code == 403
    assert (
        await quote_reschedule(client, housekeeping, confirmed, rooms.second)
    ).status_code == 403
    assert (await reschedule(client, housekeeping, confirmed, rooms.second)).status_code == 403
    assert (await reschedule(client, {}, confirmed, rooms.second)).status_code == 401
    assert (await vigencia(client, receptionist, confirmed)).status_code == 200
    assert (await reschedule(client, receptionist, confirmed, rooms.second)).status_code == 200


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

    responses = [
        await vigencia(client, own, reservation_id),
        await quote_reschedule(client, own, reservation_id, own_room),
        await reschedule(client, own, reservation_id, own_room),
    ]

    assert [response.status_code for response in responses] == [404, 404, 404]
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0
