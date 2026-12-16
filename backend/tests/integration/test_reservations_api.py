"""HU-13: POST /api/reservaciones/cotizar and POST /api/reservaciones, including the race for a room."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.enums import ReservationSource
from backend.domain.errors import RoomNotAvailableError
from backend.domain.reservations import NewReservation, NewReservationNight, NewReservationRoom
from backend.domain.users import UserRole
from backend.infrastructure.database.reservation_repository import SqlAlchemyReservationRepository
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from tests.integration.conftest import (
    CreateRoom,
    CreateRoomType,
    CreateUser,
    Rooms,
    bearer,
    login,
)
from tests.integration.reservations_helpers import (
    GUESTS_URL,
    NEW_GUEST,
    QUOTE_URL,
    create_reservation,
    reservation_body,
)
from tests.integration.tenancy import TwoHotels, bearer_header

ROOM_NOT_AVAILABLE = "room_not_available"


async def quote(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, guests: int = 2
) -> httpx.Response:
    body = reservation_body(*room_ids, guests=guests)
    return await client.post(
        QUOTE_URL,
        json={key: body[key] for key in ("check_in", "check_out", "rooms")},
        headers=headers,
    )


async def scalar(session_factory: async_sessionmaker[AsyncSession], sql: str) -> object:
    async with session_factory() as session:
        return (await session.execute(text(sql))).scalar_one()


async def count(session_factory: async_sessionmaker[AsyncSession], table: str) -> int:
    return int(await scalar(session_factory, f"SELECT count(*) FROM {table}"))  # type: ignore[call-overload]


# --- Quote ---


async def test_the_quote_breaks_the_price_down_by_room_and_night_with_deposit_and_hold(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    response = await quote(client, manager_headers, rooms.first, rooms.second, guests=3)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["nights"] == 3
    assert [room["code"] for room in body["rooms"]] == ["101", "102"]
    first = body["rooms"][0]
    assert first["extra_persons"] == 1
    assert first["exceeds_included_capacity"] is True
    assert [night["night"] for night in first["nights"]] == [
        "2026-03-10",
        "2026-03-11",
        "2026-03-12",
    ]
    assert first["nights"][0]["room_rate"] == "800.00"
    assert first["nights"][0]["total"] == "800.00"  # the type has no extra person price
    assert first["total"] == "2400.00"
    assert body["total"] == "4800.00"
    assert body["deposit_percentage"] == "50.00"
    assert body["deposit_required"] == "2400.00"
    assert body["hold_hours"] == 24
    assert body["hold_expires_at"].startswith("2026-01-02T08:00:00")


async def test_the_quote_saves_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    await quote(client, manager_headers, rooms.first)

    assert await count(session_factory, "reservations") == 0


async def test_the_quote_refuses_a_room_above_its_maximum_capacity(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    response = await quote(client, manager_headers, rooms.first, guests=5)

    assert response.status_code == 422
    assert "guests" in response.json()["details"]


async def test_the_quote_warns_with_a_409_when_a_room_is_already_taken(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, reserve
):
    await reserve(rooms.second, (date(2026, 3, 11), date(2026, 3, 12)))

    response = await quote(client, manager_headers, rooms.first, rooms.second)

    assert response.status_code == 409
    assert response.json()["code"] == ROOM_NOT_AVAILABLE
    assert response.json()["details"] == {"room_ids": [rooms.second]}


# --- Create ---


async def test_a_reservation_is_created_pending_the_deposit_with_a_hotel_folio(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await create_reservation(client, manager_headers, rooms.first, rooms.second)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["folio"] == "R-000001"
    assert body["status"] == "pending_deposit"
    assert body["source"] == "phone"
    assert body["total"] == "4800.00"
    assert body["deposit_required"] == "2400.00"
    assert body["guest"]["full_name"] == "José Muñoz"
    assert body["hold_expires_at"].startswith("2026-01-02T08:00:00")
    assert (
        await scalar(session_factory, "SELECT status::text FROM reservations") == "pending_deposit"
    )
    assert await count(session_factory, "reservation_rooms") == 2
    assert await count(session_factory, "reservation_status_history") == 1
    assert await count(session_factory, "audit_logs") == 2  # guest_created and reservation_created


async def test_folios_are_consecutive(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    first = await create_reservation(client, manager_headers, rooms.first)
    second = await create_reservation(client, manager_headers, rooms.second)

    assert (first.json()["folio"], second.json()["folio"]) == ("R-000001", "R-000002")


async def test_each_hotel_numbers_its_own_folios(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    folios = []
    for hotel in (two_hotels.a, two_hotels.b):
        room_type = await create_room_type("Doble", hotel=hotel.hotel_id)
        room = await create_room(hotel.location_id, room_type, "101", hotel=hotel.hotel_id)
        response = await create_reservation(client, bearer_header(hotel.manager.token), room)
        assert response.status_code == 201, response.text
        folios.append(response.json()["folio"])

    assert folios == ["R-000001", "R-000001"]


async def test_the_nights_keep_the_price_of_the_moment_and_the_percentage_is_copied(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
):
    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE hotel_settings SET deposit_percentage = 30"))
    created = await create_reservation(client, manager_headers, rooms.first, guests=3)
    assert created.status_code == 201, created.text

    # Later the hotel changes the price and the policy: the reservation keeps what it had.
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE room_types SET base_price = 2000, extra_person_price = 500")
        )
        await session.execute(text("UPDATE hotel_settings SET deposit_percentage = 80"))

    async with session_factory() as session:
        nights = (
            await session.execute(
                text(
                    "SELECT night_date, room_rate, extra_persons, extra_person_rate "
                    "FROM reservation_room_nights ORDER BY night_date"
                )
            )
        ).all()
        percentage = (
            await session.execute(text("SELECT deposit_percentage FROM reservations"))
        ).scalar_one()
    assert [(n.night_date, float(n.room_rate), n.extra_persons) for n in nights] == [
        (date(2026, 3, 10), 800.0, 1),
        (date(2026, 3, 11), 800.0, 1),
        (date(2026, 3, 12), 800.0, 1),
    ]
    assert float(percentage) == 30.0
    assert created.json()["deposit_percentage"] == "30.00"


async def test_a_registered_guest_is_reused(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    guest = (await client.post(GUESTS_URL, json=NEW_GUEST, headers=manager_headers)).json()

    response = await create_reservation(
        client, manager_headers, rooms.first, guest=None, guest_id=guest["id"], source="walk_in"
    )

    assert response.status_code == 201, response.text
    assert response.json()["guest"]["id"] == guest["id"]
    assert response.json()["source"] == "walk_in"
    listed = await client.get(GUESTS_URL, headers=manager_headers)
    assert len(listed.json()) == 1


async def test_a_guest_without_email_is_allowed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    response = await create_reservation(
        client, manager_headers, rooms.first, guest=NEW_GUEST | {"email": None}
    )

    assert response.status_code == 201, response.text
    assert response.json()["guest"]["email"] is None


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"guest": None}, "guest"),
        ({"guest_id": 1}, "guest"),
        ({"check_out": "2026-03-10"}, "check_out"),
        ({"check_in": "2025-12-31", "check_out": "2026-01-02"}, "check_in"),
        ({"rooms": []}, "rooms"),
    ],
)
async def test_an_invalid_reservation_is_a_422_and_saves_nothing(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
    changes: dict[str, object],
    field: str,
):
    response = await create_reservation(client, manager_headers, rooms.first, **changes)

    assert response.status_code == 422, response.text
    assert field in response.json()["details"]
    assert await count(session_factory, "reservations") == 0
    assert await count(session_factory, "guests") == 0


async def test_people_above_the_maximum_capacity_are_refused(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    response = await create_reservation(client, manager_headers, rooms.first, guests=5)

    assert response.status_code == 422
    assert "guests" in response.json()["details"]


async def test_a_guest_or_room_of_another_hotel_is_an_invalid_reference(
    client: httpx.AsyncClient, two_hotels: TwoHotels, rooms: Rooms, create_user: CreateUser
):
    foreign = bearer_header(two_hotels.b.manager.token)
    foreign_guest = (await client.post(GUESTS_URL, json=NEW_GUEST, headers=foreign)).json()
    await create_user(email="gerente@hotel.mx", role=UserRole.MANAGER)
    own = bearer(await login(client, "gerente@hotel.mx"))

    with_foreign_guest = await create_reservation(
        client, own, rooms.first, guest=None, guest_id=foreign_guest["id"]
    )
    with_foreign_room = await create_reservation(client, foreign, rooms.first)

    assert with_foreign_guest.status_code == 422
    assert with_foreign_room.status_code == 422


# --- Overbooking ---


async def test_a_room_that_is_no_longer_free_is_a_409_and_nothing_is_saved(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve,
    session_factory: async_sessionmaker[AsyncSession],
):
    await reserve(rooms.second, (date(2026, 3, 12), date(2026, 3, 14)))

    response = await create_reservation(client, manager_headers, rooms.first, rooms.second)

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == ROOM_NOT_AVAILABLE
    assert body["details"] == {"room_ids": [rooms.second]}
    assert "reservación" in body["message"]
    assert await count(session_factory, "reservations") == 1  # only the one inserted by the test
    assert await count(session_factory, "guests") == 1  # the new guest was rolled back too


async def test_a_stay_that_only_touches_the_edge_of_another_is_allowed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    first = await create_reservation(client, manager_headers, rooms.first)
    next_stay = await create_reservation(
        client, manager_headers, rooms.first, check_in="2026-03-13", check_out="2026-03-15"
    )

    assert (first.status_code, next_stay.status_code) == (201, 201)


async def test_a_cancelled_reservation_frees_the_room(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, reserve
):
    await reserve(rooms.first, (date(2026, 3, 10), date(2026, 3, 13)), "cancelled", released=True)

    assert (await create_reservation(client, manager_headers, rooms.first)).status_code == 201


@pytest.mark.parametrize("simultaneous", [2, 6])
async def test_simultaneous_reservations_of_the_same_room_and_dates_create_only_one(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
    simultaneous: int,
):
    """Each request has its own session and transaction; the second waits for the lock of the first."""
    responses = await asyncio.gather(
        *(
            create_reservation(
                client,
                manager_headers,
                rooms.first,
                guest=NEW_GUEST | {"full_name": f"Huésped {index}"},
            )
            for index in range(simultaneous)
        )
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [201] + [409] * (simultaneous - 1)
    assert {r.json()["code"] for r in responses if r.status_code == 409} == {ROOM_NOT_AVAILABLE}
    assert await count(session_factory, "reservations") == 1
    assert await count(session_factory, "reservation_rooms") == 1
    assert await count(session_factory, "guests") == 1  # the losers rolled back their new guest
    assert await scalar(session_factory, "SELECT folio FROM reservations") == "R-000001"


async def test_simultaneous_reservations_of_different_rooms_all_succeed_with_distinct_folios(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    responses = await asyncio.gather(
        create_reservation(client, manager_headers, rooms.first, rooms.second),
        create_reservation(
            client, manager_headers, rooms.second, check_in="2026-04-01", check_out="2026-04-03"
        ),
        create_reservation(
            client, manager_headers, rooms.first, check_in="2026-04-01", check_out="2026-04-03"
        ),
    )

    assert [response.status_code for response in responses] == [201, 201, 201]
    assert sorted(response.json()["folio"] for response in responses) == [
        "R-000001",
        "R-000002",
        "R-000003",
    ]


async def test_the_exclusion_constraint_alone_also_answers_with_the_same_conflict(
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    rooms: Rooms,
    reserve,
    create_user: CreateUser,
):
    """Even if a caller skipped the lock and the check, the database refuses the overlap (RF-16)."""
    await reserve(rooms.first, (date(2026, 3, 10), date(2026, 3, 13)))
    user_id = await create_user()
    async with app_session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        guest_id = (
            await session.execute(
                text(
                    "INSERT INTO guests (full_name, phone) VALUES ('Ana', '5551234567') RETURNING id"
                )
            )
        ).scalar_one()
        night = NewReservationNight(date(2026, 3, 11), None, Decimal(800), 0, Decimal(0))
        room = NewReservationRoom(rooms.first, date(2026, 3, 11), date(2026, 3, 12), 2, (night,))
        new_reservation = NewReservation(
            folio="R-000900",
            guest_id=guest_id,
            source=ReservationSource.PHONE,
            deposit_percentage=Decimal(50),
            hold_expires_at=datetime(2026, 1, 2, tzinfo=UTC),
            created_by=user_id,
            rooms=(room,),
        )

        with pytest.raises(RoomNotAvailableError) as error:
            await SqlAlchemyReservationRepository(session).add(new_reservation)

    assert error.value.code == ROOM_NOT_AVAILABLE


# --- Permissions ---


async def test_the_receptionist_can_quote_and_create_but_housekeeping_cannot(
    client: httpx.AsyncClient, create_user: CreateUser, create_location, rooms: Rooms
):
    location = await create_location("Torre")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await quote(client, receptionist, rooms.first)).status_code == 200
    assert (await create_reservation(client, receptionist, rooms.first)).status_code == 201
    assert (await quote(client, housekeeping, rooms.second)).status_code == 403
    assert (await create_reservation(client, housekeeping, rooms.second)).status_code == 403
    assert (await create_reservation(client, {}, rooms.second)).status_code == 401
