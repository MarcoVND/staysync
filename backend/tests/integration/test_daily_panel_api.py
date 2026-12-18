"""HU-45: GET /api/panel-del-dia, the home screen of the front desk."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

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
    bearer,
    login,
)
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.unit.fakes import FakeClock

PANEL_URL = "/api/panel-del-dia"
SHIFTS_URL = "/api/caja/turnos"
Factory = async_sessionmaker[AsyncSession]
# The fake clock is 2026-01-01 08:00 UTC: 02:00 of the 1st in Mexico City.
TODAY = date(2026, 1, 1)
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)
SECTIONS = ("arrivals", "departures", "expiring_holds", "overdue_arrivals")


async def insert_reservation(
    session_factory: Factory,
    hotel: int,
    room_id: int,
    *,
    status: str,
    check_in: date,
    check_out: date,
    folio: str,
    guests: int = 2,
    nightly_rate: str | None = None,
    hold_expires_at: datetime | None = None,
    guest_name: str = "Lucía Pérez",
) -> int:
    """A reservation of one room; with `nightly_rate` its nights are priced, so it has a balance."""
    async with session_factory() as session, session.begin():
        params = {"hotel_id": hotel}
        guest_id = (
            await session.execute(
                text(
                    "INSERT INTO guests (hotel_id, full_name, phone) "
                    "VALUES (:hotel_id, :name, '5551234567') RETURNING id"
                ),
                params | {"name": guest_name},
            )
        ).scalar_one()
        creator_id = (
            await session.execute(
                text(
                    "INSERT INTO users (hotel_id, full_name, email, role) VALUES "
                    "(:hotel_id, 'Creador', :email, 'manager') RETURNING id"
                ),
                params | {"email": f"{folio.lower()}@creador.mx"},
            )
        ).scalar_one()
        reservation_id = (
            await session.execute(
                text(
                    "INSERT INTO reservations (hotel_id, folio, guest_id, status, "
                    "deposit_percentage, created_by, hold_expires_at, cancellation_type) VALUES "
                    "(:hotel_id, :folio, :guest_id, CAST(:status AS reservation_status), 50, "
                    ":creator_id, :hold, "
                    "CASE WHEN :status = 'cancelled' THEN 'guest_request'::cancellation_type END) "
                    "RETURNING id"
                ),
                params
                | {
                    "folio": folio,
                    "guest_id": guest_id,
                    "status": status,
                    "creator_id": creator_id,
                    "hold": hold_expires_at,
                },
            )
        ).scalar_one()
        reservation_room_id = (
            await session.execute(
                text(
                    "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, "
                    "check_in_date, check_out_date, guests_count) VALUES "
                    "(:hotel_id, :reservation_id, :room_id, :check_in, :check_out, :guests) "
                    "RETURNING id"
                ),
                params
                | {
                    "reservation_id": reservation_id,
                    "room_id": room_id,
                    "check_in": check_in,
                    "check_out": check_out,
                    "guests": guests,
                },
            )
        ).scalar_one()
        if nightly_rate is not None:
            await session.execute(
                text(
                    "INSERT INTO reservation_room_nights (hotel_id, reservation_room_id, "
                    "night_date, room_rate) SELECT :hotel_id, :reservation_room_id, night::date, "
                    ":rate FROM generate_series(CAST(:check_in AS date), "
                    "CAST(:check_out AS date) - 1, interval '1 day') AS night"
                ),
                params
                | {
                    "reservation_room_id": reservation_room_id,
                    "rate": nightly_rate,
                    "check_in": check_in,
                    "check_out": check_out,
                },
            )
        return reservation_id


class Hotel:
    """The data of the main test hotel: two locations with two rooms each, and a way to book them."""

    def __init__(self, session_factory: Factory, hotel_id: int) -> None:
        self.session_factory = session_factory
        self.hotel_id = hotel_id
        self.rooms: dict[str, int] = {}
        self.centro = 0
        self.norte = 0
        self._folios = 0

    async def book(self, room_code: str, **fields) -> int:
        self._folios += 1
        fields.setdefault("folio", f"R-{self._folios:04d}")
        return await insert_reservation(
            self.session_factory, self.hotel_id, self.rooms[room_code], **fields
        )


@pytest.fixture
async def hotel(
    session_factory: Factory,
    hotel_id: int,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
) -> Hotel:
    data = Hotel(session_factory, hotel_id)
    data.centro, data.norte = await create_location("Centro"), await create_location("Torre Norte")
    room_type = await create_room_type("Doble")
    for code, location in (("101", data.centro), ("102", data.centro), ("201", data.norte)):
        data.rooms[code] = await create_room(location, room_type, code)
    data.rooms["202"] = await create_room(data.norte, room_type, "202", status="dirty")
    return data


@pytest.fixture
async def receptionist_headers(create_user: CreateUser, client: httpx.AsyncClient):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa Recepción")
    return bearer(await login(client, "rosa@hotel.mx"))


async def get_panel(client: httpx.AsyncClient, headers: dict[str, str], **params) -> dict:
    response = await client.get(PANEL_URL, params=params, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def folios(panel: dict, section: str) -> list[str]:
    return [item["folio"] for item in panel[section]]


def counts(panel: dict) -> dict[str, int]:
    return {item["status"]: item["count"] for item in panel["room_status_counts"]}


async def test_the_empty_hotel_has_empty_sections_and_a_count_for_every_room_status(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    panel = await get_panel(client, manager_headers)

    assert panel["date"] == "2026-01-01"
    assert all(panel[section] == [] for section in SECTIONS)
    assert counts(panel) == {
        "available": 0,
        "occupied": 0,
        "dirty": 0,
        "cleaning": 0,
        "out_of_service": 0,
    }
    assert panel["my_cash_shift"] is None


async def test_arrivals_are_the_reservations_that_start_today_and_have_not_checked_in(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    await hotel.book(
        "101",
        status="confirmed",
        check_in=TODAY,
        check_out=TODAY + timedelta(days=2),
        folio="R-CONF",
        guests=3,
        nightly_rate="800",
        guest_name="Ana Confirmada",
    )
    await hotel.book(
        "102", status="pending_deposit", check_in=TODAY, check_out=TOMORROW, folio="R-PEND"
    )
    await hotel.book("201", status="in_house", check_in=TODAY, check_out=TOMORROW, folio="R-IN")
    await hotel.book("202", status="cancelled", check_in=TODAY, check_out=TOMORROW, folio="R-CAN")
    await hotel.book(
        "201", status="confirmed", check_in=TOMORROW, check_out=TODAY + timedelta(2), folio="R-MAN"
    )

    panel = await get_panel(client, manager_headers)

    assert folios(panel, "arrivals") == ["R-CONF", "R-PEND"]
    first = panel["arrivals"][0]
    assert first["id"] > 0
    assert first["guest_name"] == "Ana Confirmada"
    assert first["room_codes"] == ["101"]
    assert first["guests_count"] == 3
    assert first["status"] == "confirmed"
    assert Decimal(first["balance_due"]) == Decimal("1600.00")
    assert (first["check_in_date"], first["check_out_date"]) == ("2026-01-01", "2026-01-03")


async def test_departures_are_the_guests_in_the_hotel_that_leave_today_with_their_balance(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    await hotel.book(
        "101",
        status="in_house",
        check_in=YESTERDAY,
        check_out=TODAY,
        folio="R-SALE",
        nightly_rate="900",
    )
    await hotel.book(
        "102", status="in_house", check_in=YESTERDAY, check_out=TOMORROW, folio="R-QUEDA"
    )
    await hotel.book("201", status="completed", check_in=YESTERDAY, check_out=TODAY, folio="R-FIN")

    panel = await get_panel(client, manager_headers)

    assert folios(panel, "departures") == ["R-SALE"]
    assert Decimal(panel["departures"][0]["balance_due"]) == Decimal("900.00")
    assert panel["arrivals"] == []


async def test_overdue_arrivals_are_confirmed_reservations_of_past_days_oldest_first(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    await hotel.book(
        "101", status="confirmed", check_in=YESTERDAY, check_out=TOMORROW, folio="R-AYER"
    )
    await hotel.book(
        "102",
        status="confirmed",
        check_in=TODAY - timedelta(days=5),
        check_out=TODAY,
        folio="R-ANTIGUA",
    )
    await hotel.book("201", status="no_show", check_in=YESTERDAY, check_out=TODAY, folio="R-NOSHOW")
    await hotel.book("202", status="in_house", check_in=YESTERDAY, check_out=TOMORROW, folio="R-IN")

    panel = await get_panel(client, manager_headers)

    assert folios(panel, "overdue_arrivals") == ["R-ANTIGUA", "R-AYER"]
    assert panel["arrivals"] == []


async def test_expiring_holds_are_pending_deposits_that_end_today_the_soonest_first(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    now = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    future_stay = (date(2026, 3, 10), date(2026, 3, 12))
    await hotel.book(
        "101", status="pending_deposit", check_in=future_stay[0], check_out=future_stay[1],
        folio="R-TARDE", hold_expires_at=now + timedelta(hours=10),  # 20:00 of the hotel day
    )  # fmt: skip
    await hotel.book(
        "102", status="pending_deposit", check_in=future_stay[0], check_out=future_stay[1],
        folio="R-PRONTO", hold_expires_at=now + timedelta(minutes=30),
    )  # fmt: skip
    await hotel.book(
        "201", status="pending_deposit", check_in=future_stay[0], check_out=future_stay[1],
        folio="R-LEJOS", hold_expires_at=now + timedelta(days=2),
    )  # fmt: skip
    await hotel.book(
        "202", status="confirmed", check_in=future_stay[0], check_out=future_stay[1],
        folio="R-CONF", hold_expires_at=now + timedelta(minutes=30),
    )  # fmt: skip

    panel = await get_panel(client, manager_headers)

    assert folios(panel, "expiring_holds") == ["R-PRONTO", "R-TARDE"]
    assert panel["expiring_holds"][0]["hold_expires_at"].startswith("2026-01-01T08:30:00")
    assert panel["expiring_holds"][0]["status"] == "pending_deposit"


async def test_room_status_counts_cover_every_status_and_skip_inactive_rooms(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    room_type = await create_room_type("Suite")
    await create_room(hotel.centro, room_type, "301", status="occupied")
    await create_room(hotel.norte, room_type, "302", status="cleaning")
    await create_room(hotel.norte, room_type, "303", status="out_of_service")
    await create_room(hotel.norte, room_type, "304", status="dirty", is_active=False)

    panel = await get_panel(client, manager_headers)

    assert counts(panel) == {
        "available": 3,
        "occupied": 1,
        "dirty": 1,
        "cleaning": 1,
        "out_of_service": 1,
    }
    assert [item["status"] for item in panel["room_status_counts"]][:2] == ["available", "occupied"]


async def test_the_location_filter_narrows_every_section_and_the_room_counts(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    stay = {"check_in": TODAY, "check_out": TOMORROW}
    await hotel.book("101", status="confirmed", folio="R-CENTRO", **stay)
    await hotel.book("201", status="confirmed", folio="R-NORTE", **stay)
    await hotel.book(
        "102", status="in_house", check_in=YESTERDAY, check_out=TODAY, folio="R-S-CENTRO"
    )
    await hotel.book(
        "202", status="in_house", check_in=YESTERDAY, check_out=TODAY, folio="R-S-NORTE"
    )
    await hotel.book(
        "101",
        status="confirmed",
        check_in=TODAY - timedelta(3),
        check_out=YESTERDAY,
        folio="R-V-CENTRO",
    )
    await hotel.book(
        "201",
        status="confirmed",
        check_in=TODAY - timedelta(3),
        check_out=YESTERDAY,
        folio="R-V-NORTE",
    )

    everywhere = await get_panel(client, manager_headers)
    centro = await get_panel(client, manager_headers, location_id=hotel.centro)
    norte = await get_panel(client, manager_headers, location_id=hotel.norte)

    assert folios(everywhere, "arrivals") == ["R-CENTRO", "R-NORTE"]
    assert counts(everywhere)["available"] == 3
    assert folios(centro, "arrivals") == ["R-CENTRO"]
    assert folios(centro, "departures") == ["R-S-CENTRO"]
    assert folios(centro, "overdue_arrivals") == ["R-V-CENTRO"]
    assert counts(centro) == {
        "available": 2,
        "occupied": 0,
        "dirty": 0,
        "cleaning": 0,
        "out_of_service": 0,
    }
    assert folios(norte, "arrivals") == ["R-NORTE"]
    assert folios(norte, "departures") == ["R-S-NORTE"]
    assert counts(norte)["available"] == 1
    assert counts(norte)["dirty"] == 1


async def test_a_released_room_does_not_put_the_reservation_in_that_location(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
):
    reservation_id = await hotel.book("101", status="confirmed", check_in=TODAY, check_out=TOMORROW)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservation_rooms SET released_at = now() WHERE reservation_id = :id"),
            {"id": reservation_id},
        )

    panel = await get_panel(client, manager_headers, location_id=hotel.centro)

    assert panel["arrivals"] == []


async def test_a_location_without_activity_has_every_section_empty(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_location: CreateLocation,
):
    await hotel.book("101", status="confirmed", check_in=TODAY, check_out=TOMORROW)
    empty_location = await create_location("Sin movimiento")

    panel = await get_panel(client, manager_headers, location_id=empty_location)

    assert all(panel[section] == [] for section in SECTIONS)
    assert sum(counts(panel).values()) == 0


async def test_today_is_the_day_of_the_hotel_near_midnight(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    hotel: Hotel,
    clock: FakeClock,
):
    await hotel.book("101", status="confirmed", check_in=TODAY, check_out=TOMORROW, folio="R-HOY")
    await hotel.book(
        "102",
        status="confirmed",
        check_in=TOMORROW,
        check_out=TOMORROW + timedelta(1),
        folio="R-MANANA",
    )
    # 05:58 UTC of the 2nd is 23:58 of the 1st in Mexico City: still the 1st at the hotel.
    clock.advance(datetime(2026, 1, 2, 5, 58, tzinfo=UTC) - clock.now())
    await create_user(email="noche@hotel.mx", role=UserRole.MANAGER)
    headers = bearer(await login(client, "noche@hotel.mx"))

    before_midnight = await get_panel(client, headers)
    clock.advance(timedelta(minutes=2))  # midnight there: the 2nd
    after_midnight = await get_panel(client, headers)

    assert before_midnight["date"] == "2026-01-01"
    assert folios(before_midnight, "arrivals") == ["R-HOY"]
    assert after_midnight["date"] == "2026-01-02"
    assert folios(after_midnight, "arrivals") == ["R-MANANA"]
    assert folios(after_midnight, "overdue_arrivals") == ["R-HOY"]


async def test_the_time_zone_of_the_hotel_settings_decides_today(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hotel: Hotel,
    session_factory: Factory,
):
    await hotel.book("101", status="confirmed", check_in=TODAY, check_out=TOMORROW, folio="R-HOY")
    await hotel.book(
        "102",
        status="confirmed",
        check_in=TOMORROW,
        check_out=TOMORROW + timedelta(1),
        folio="R-MANANA",
    )
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotel_settings SET timezone = 'Asia/Tokyo' WHERE hotel_id = :id"),
            {"id": hotel.hotel_id},
        )

    panel = await get_panel(client, manager_headers)  # 08:00 UTC is 17:00 of the 1st in Tokyo

    assert panel["date"] == "2026-01-01"
    assert folios(panel, "arrivals") == ["R-HOY"]
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotel_settings SET timezone = 'Pacific/Auckland' WHERE hotel_id = :id"),
            {"id": hotel.hotel_id},
        )

    auckland = await get_panel(client, manager_headers)  # 21:00 of the 1st in Auckland (UTC+13)

    assert auckland["date"] == "2026-01-01"


async def test_the_panel_shows_the_own_open_shift_of_the_user(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    opened = await client.post(
        SHIFTS_URL,
        json={"location_id": hotel.centro, "opening_float": "500"},
        headers=manager_headers,
    )
    assert opened.status_code == 201, opened.text

    shift = (await get_panel(client, manager_headers))["my_cash_shift"]

    assert shift["id"] == opened.json()["id"]
    assert shift["location_id"] == hotel.centro
    assert shift["location_name"] == "Centro"
    assert shift["opened_at"].startswith("2026-01-01T08:00:00")
    assert Decimal(shift["expected_cash"]) == Decimal("500.00")
    assert Decimal(shift["total_collected"]) == Decimal("0.00")


async def test_the_shift_does_not_depend_on_the_location_filter(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    await client.post(
        SHIFTS_URL,
        json={"location_id": hotel.centro, "opening_float": "0"},
        headers=manager_headers,
    )

    panel = await get_panel(client, manager_headers, location_id=hotel.norte)

    assert panel["my_cash_shift"]["location_id"] == hotel.centro


async def test_the_receptionist_sees_the_panel_but_not_the_shift_of_the_manager(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    receptionist_headers: dict[str, str],
    hotel: Hotel,
):
    await client.post(
        SHIFTS_URL,
        json={"location_id": hotel.centro, "opening_float": "800"},
        headers=manager_headers,
    )
    await hotel.book("101", status="confirmed", check_in=TODAY, check_out=TOMORROW, folio="R-HOY")

    panel = await get_panel(client, receptionist_headers)

    assert folios(panel, "arrivals") == ["R-HOY"]
    assert panel["my_cash_shift"] is None
    own = await client.post(
        SHIFTS_URL,
        json={"location_id": hotel.centro, "opening_float": "100"},
        headers=receptionist_headers,
    )
    assert (await get_panel(client, receptionist_headers))["my_cash_shift"]["id"] == own.json()[
        "id"
    ]
    assert (await get_panel(client, manager_headers))["my_cash_shift"]["id"] != own.json()["id"]


async def test_a_closed_shift_is_not_shown(
    client: httpx.AsyncClient, manager_headers: dict[str, str], hotel: Hotel
):
    opened = await client.post(
        SHIFTS_URL,
        json={"location_id": hotel.centro, "opening_float": "0"},
        headers=manager_headers,
    )
    closed = await client.post(
        f"{SHIFTS_URL}/{opened.json()['id']}/cerrar",
        json={"counted_cash": "0"},
        headers=manager_headers,
    )
    assert closed.status_code == 200, closed.text

    assert (await get_panel(client, manager_headers))["my_cash_shift"] is None


async def test_housekeeping_cannot_open_the_panel(
    client: httpx.AsyncClient, create_user: CreateUser, hotel: Hotel
):
    await create_user(
        email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=hotel.centro
    )
    headers = bearer(await login(client, "limpieza@hotel.mx"))

    response = await client.get(PANEL_URL, headers=headers)

    assert response.status_code == 403


async def test_without_a_session_the_panel_is_a_401(client: httpx.AsyncClient):
    assert (await client.get(PANEL_URL)).status_code == 401


async def test_a_hotel_never_sees_the_activity_or_the_rooms_of_another_one(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: Factory,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    a, b = two_hotels.a, two_hotels.b
    for hotel, code, status in ((a, "A-101", "available"), (b, "B-101", "occupied")):
        room_type = await create_room_type("Doble", hotel=hotel.hotel_id)
        room = await create_room(
            hotel.location_id, room_type, code, hotel=hotel.hotel_id, status=status
        )
        await insert_reservation(
            session_factory,
            hotel.hotel_id,
            room,
            status="confirmed",
            check_in=TODAY,
            check_out=TOMORROW,
            folio=f"R-{code}",
            guest_name=f"Huésped {code}",
        )

    panel_a = await get_panel(client, bearer_header(a.manager.token))
    panel_b = await get_panel(client, bearer_header(b.manager.token))
    other_location = await get_panel(
        client, bearer_header(a.manager.token), location_id=b.location_id
    )

    assert folios(panel_a, "arrivals") == ["R-A-101"]
    assert folios(panel_b, "arrivals") == ["R-B-101"]
    assert counts(panel_a)["available"] == 1
    assert counts(panel_a)["occupied"] == 0
    assert counts(panel_b)["occupied"] == 1
    assert "B-101" not in str(panel_a)
    assert other_location["arrivals"] == []
    assert sum(counts(other_location).values()) == 0
