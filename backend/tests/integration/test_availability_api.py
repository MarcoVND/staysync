"""HU-12: GET /api/disponibilidad and GET /api/calendario."""

import statistics
import time
from datetime import date, timedelta

import httpx
import pytest
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine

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
from tests.integration.users_helpers import SessionFactory

AVAILABILITY_URL = "/api/disponibilidad"
CALENDAR_URL = "/api/calendario"
# The stay used by most tests: the nights of March 10th, 11th and 12th.
STAY = {"check_in": "2026-03-10", "check_out": "2026-03-13"}
PERFORMANCE_BUDGET_SECONDS = 0.3


@pytest.fixture
async def manager_headers(create_user: CreateUser, client: httpx.AsyncClient) -> dict[str, str]:
    await create_user(email="gerente@hotel.mx", role=UserRole.MANAGER)
    return bearer(await login(client, "gerente@hotel.mx"))


async def codes(client: httpx.AsyncClient, headers: dict[str, str], **params: object) -> list[str]:
    response = await client.get(AVAILABILITY_URL, params=STAY | params, headers=headers)
    assert response.status_code == 200, response.text
    return [room["code"] for room in response.json()["rooms"]]


# --- Criterion: excludes reserved, out of service and inactive rooms ---


async def test_only_the_free_rooms_are_listed(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
):
    location, double = await create_location(), await create_room_type("Doble")
    await create_room(location, double, "101")
    reserved = await create_room(location, double, "102")
    touching = await create_room(location, double, "103")
    released = await create_room(location, double, "104")
    await create_room(location, double, "105", status="out_of_service")
    await create_room(location, double, "106", is_active=False)
    await create_room(location, double, "107", status="occupied")
    await reserve(reserved, (date(2026, 3, 12), date(2026, 3, 14)))
    await reserve(touching, (date(2026, 3, 8), date(2026, 3, 10)))
    await reserve(released, STAY_RANGE, "cancelled", released=True)

    assert await codes(client, manager_headers) == ["101", "103", "104", "107"]


STAY_RANGE = (date(2026, 3, 10), date(2026, 3, 13))


async def test_every_reservation_status_that_keeps_the_room_blocks_it(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
):
    location, double = await create_location(), await create_room_type("Doble")
    for index, status in enumerate(["pending_deposit", "confirmed", "in_house", "completed"]):
        room_id = await create_room(location, double, f"20{index}")
        await reserve(room_id, STAY_RANGE, status)
    free = await create_room(location, double, "300")

    assert await codes(client, manager_headers) == ["300"]
    assert free


# --- Criterion: filters by dates, location, type and people ---


async def test_the_search_filters_by_location_type_and_people(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    centro, torre = await create_location("Centro"), await create_location("Torre")
    double, suite = await create_room_type("Doble"), await create_room_type("Suite")
    await create_room(centro, double, "101")
    await create_room(centro, suite, "102")
    await create_room(torre, double, "201")

    assert await codes(client, manager_headers) == ["101", "102", "201"]
    assert await codes(client, manager_headers, location_id=torre) == ["201"]
    assert await codes(client, manager_headers, room_type_id=suite) == ["102"]
    assert await codes(client, manager_headers, location_id=centro, room_type_id=double) == ["101"]
    assert await codes(client, manager_headers, guests=4) == ["101", "102", "201"]
    assert await codes(client, manager_headers, guests=5) == []  # the type holds up to 4


async def test_the_response_carries_the_room_type_capacity_and_the_rate(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    location, double = await create_location("Centro"), await create_room_type("Doble")
    room_id = await create_room(location, double, "101")

    response = await client.get(
        AVAILABILITY_URL, params=STAY | {"guests": 2}, headers=manager_headers
    )

    assert response.status_code == 200
    assert response.json() == {
        "check_in": "2026-03-10",
        "check_out": "2026-03-13",
        "nights": 3,
        "guests": 2,
        "rooms": [
            {
                "id": room_id,
                "code": "101",
                "location": {"id": location, "name": "Centro"},
                "room_type": {"id": double, "name": "Doble", "category": "room"},
                "included_capacity": 2,
                "max_capacity": 4,
                "nightly_rate": "800.00",
                "estimated_total": "2400.00",
            }
        ],
    }


# --- Criterion: rate and estimated total come from the rate service ---


async def test_the_rate_and_total_match_the_quote_of_the_rate_service(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    session_factory: SessionFactory,
    hotel_id: int,
):
    location, double = await create_location(), await create_room_type("Doble")
    await create_room(location, double, "101")
    async with session_factory() as session, session.begin():
        season_id = (
            await session.execute(
                text(
                    "INSERT INTO seasons (hotel_id, name, start_date, end_date) "
                    "VALUES (:hotel_id, 'Primavera', '2026-03-12', '2026-03-20') RETURNING id"
                ),
                {"hotel_id": hotel_id},
            )
        ).scalar_one()
        await session.execute(
            text(
                "INSERT INTO season_rates (hotel_id, season_id, room_type_id, price_per_night) "
                "VALUES (:hotel_id, :season_id, :room_type_id, 1100)"
            ),
            {"hotel_id": hotel_id, "season_id": season_id, "room_type_id": double},
        )

    response = await client.get(
        AVAILABILITY_URL, params=STAY | {"guests": 3}, headers=manager_headers
    )
    quote = await client.get(
        "/api/tarifas/cotizacion",
        params={
            "room_type_id": double,
            "check_in": "2026-03-10",
            "check_out": "2026-03-13",
            "guests": 3,
        },
        headers=manager_headers,
    )

    room = response.json()["rooms"][0]
    assert quote.json()["total"] == room["estimated_total"] == "2700.00"
    assert room["nightly_rate"] == "900.00"


# --- Criterion: calendar by room, grouped by location ---


async def test_the_calendar_groups_rooms_by_location_with_their_reservations(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
    reserve,
):
    centro, torre = await create_location("Centro"), await create_location("Torre")
    double = await create_room_type("Doble")
    room_101 = await create_room(centro, double, "101")
    broken = await create_room(torre, double, "201", status="out_of_service")
    await create_room(torre, double, "202", is_active=False)
    reservation_id = await reserve(
        room_101, (date(2026, 3, 9), date(2026, 3, 11)), "in_house", folio="R-0042"
    )
    await reserve(room_101, STAY_RANGE, "cancelled", released=True, folio="R-0043")
    await reserve(room_101, (date(2026, 4, 1), date(2026, 4, 3)), folio="R-0044")

    response = await client.get(CALENDAR_URL, params=STAY, headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert [
        (loc["name"], [room["code"] for room in loc["rooms"]]) for loc in body["locations"]
    ] == [
        ("Centro", ["101"]),
        ("Torre", ["201"]),
    ]
    first = body["locations"][0]["rooms"][0]
    assert first["bookings"] == [
        {
            "reservation_id": reservation_id,
            "folio": "R-0042",
            "status": "in_house",
            "guest_name": "Huésped",
            "check_in": "2026-03-09",
            "check_out": "2026-03-11",
        }
    ]
    shaded = body["locations"][1]["rooms"][0]
    assert (shaded["id"], shaded["is_out_of_service"], shaded["status"]) == (
        broken,
        True,
        "out_of_service",
    )
    assert first["is_out_of_service"] is False


async def test_the_calendar_filters_by_location_and_type(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    centro, torre = await create_location("Centro"), await create_location("Torre")
    double, suite = await create_room_type("Doble"), await create_room_type("Suite")
    await create_room(centro, double, "101")
    await create_room(torre, suite, "201")

    by_location = await client.get(
        CALENDAR_URL, params=STAY | {"location_id": torre}, headers=manager_headers
    )
    by_type = await client.get(
        CALENDAR_URL, params=STAY | {"room_type_id": double}, headers=manager_headers
    )

    assert [loc["name"] for loc in by_location.json()["locations"]] == ["Torre"]
    assert [loc["name"] for loc in by_type.json()["locations"]] == ["Centro"]


# --- Validation ---


@pytest.mark.parametrize("url", [AVAILABILITY_URL, CALENDAR_URL])
@pytest.mark.parametrize(
    ("params", "field", "message"),
    [
        (
            {"check_in": "2026-03-10", "check_out": "2026-03-10"},
            "check_out",
            "La salida debe ser posterior a la llegada",
        ),
        (
            {"check_in": "2026-03-10", "check_out": "2026-03-09"},
            "check_out",
            "La salida debe ser posterior a la llegada",
        ),
        (
            {"check_in": "2026-01-01", "check_out": "2026-04-04"},
            "check_out",
            "El rango no puede pasar de 92 días",
        ),
    ],
)
async def test_invalid_ranges_answer_422_in_spanish(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    url: str,
    params: dict[str, str],
    field: str,
    message: str,
):
    response = await client.get(url, params=params, headers=manager_headers)

    assert response.status_code == 422
    assert response.json()["details"][field] == [message]


async def test_the_search_needs_at_least_one_guest(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.get(
        AVAILABILITY_URL, params=STAY | {"guests": 0}, headers=manager_headers
    )

    assert response.status_code == 422
    assert response.json()["details"]["guests"] == ["Debe haber al menos una persona"]


async def test_the_dates_are_required(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    assert (await client.get(AVAILABILITY_URL, headers=manager_headers)).status_code == 422
    assert (await client.get(CALENDAR_URL, headers=manager_headers)).status_code == 422


# --- Permissions ---


@pytest.mark.parametrize(
    ("role", "expected"),
    [(UserRole.MANAGER, 200), (UserRole.RECEPTIONIST, 200), (UserRole.HOUSEKEEPING, 403)],
)
@pytest.mark.parametrize("url", [AVAILABILITY_URL, CALENDAR_URL])
async def test_managers_and_receptionists_see_the_availability_housekeeping_does_not(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    url: str,
    role: UserRole,
    expected: int,
):
    location_id = await create_location()
    await create_user(email="usuario@hotel.mx", role=role, location_id=location_id)
    token = await login(client, "usuario@hotel.mx")

    response = await client.get(url, params=STAY, headers=bearer(token))

    assert response.status_code == expected


@pytest.mark.parametrize("url", [AVAILABILITY_URL, CALENDAR_URL])
async def test_the_availability_needs_a_session(client: httpx.AsyncClient, url: str):
    assert (await client.get(url, params=STAY)).status_code == 401


# --- Tenancy ---


async def test_a_hotel_never_sees_the_rooms_or_reservations_of_another(
    client: httpx.AsyncClient,
    two_hotels: TwoHotels,
    session_factory: SessionFactory,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    hotel_a, hotel_b = two_hotels.a, two_hotels.b
    double_a = await create_room_type("Doble", hotel=hotel_a.hotel_id)
    double_b = await create_room_type("Doble", hotel=hotel_b.hotel_id)
    await create_room(hotel_a.location_id, double_a, "A-1", hotel=hotel_a.hotel_id)
    room_b = await create_room(hotel_b.location_id, double_b, "B-1", hotel=hotel_b.hotel_id)
    await _reserve_in(session_factory, hotel_b.hotel_id, room_b)

    available = await client.get(
        AVAILABILITY_URL, params=STAY, headers=bearer_header(hotel_a.manager.token)
    )
    calendar = await client.get(
        CALENDAR_URL, params=STAY, headers=bearer_header(hotel_a.manager.token)
    )

    assert [room["code"] for room in available.json()["rooms"]] == ["A-1"]
    assert [
        (room["code"], room["bookings"])
        for location in calendar.json()["locations"]
        for room in location["rooms"]
    ] == [("A-1", [])]
    assert "B-1" not in calendar.text
    other = await client.get(
        CALENDAR_URL, params=STAY, headers=bearer_header(hotel_b.manager.token)
    )
    assert [
        b["folio"] for loc in other.json()["locations"] for r in loc["rooms"] for b in r["bookings"]
    ] == ["B-0001"]


async def _reserve_in(session_factory: SessionFactory, hotel_id: int, room_id: int) -> None:
    async with session_factory() as session, session.begin():
        params = {"hotel_id": hotel_id, "room_id": room_id}
        guest_id = (
            await session.execute(
                text(
                    "INSERT INTO guests (hotel_id, full_name, phone) "
                    "VALUES (:hotel_id, 'Huésped B', '5551234567') RETURNING id"
                ),
                params,
            )
        ).scalar_one()
        user_id = (
            await session.execute(
                text("SELECT id FROM users WHERE hotel_id = :hotel_id LIMIT 1"), params
            )
        ).scalar_one()
        reservation_id = (
            await session.execute(
                text(
                    "INSERT INTO reservations (hotel_id, folio, guest_id, deposit_percentage, created_by) "
                    "VALUES (:hotel_id, 'B-0001', :guest_id, 50, :user_id) RETURNING id"
                ),
                params | {"guest_id": guest_id, "user_id": user_id},
            )
        ).scalar_one()
        await session.execute(
            text(
                "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, "
                "check_out_date, guests_count) VALUES (:hotel_id, :reservation_id, :room_id, "
                "'2026-03-10', '2026-03-13', 1)"
            ),
            params | {"reservation_id": reservation_id},
        )


# --- Performance: 30 rooms, 60 days, a constant number of queries ---


async def _seed_busy_hotel(
    session_factory: SessionFactory, hotel_id: int, rooms: int, days: int, first_day: date
) -> None:
    """`rooms` rooms in 3 locations, each with a 4 night reservation every 6 nights, plus 2 seasons."""
    async with session_factory() as session, session.begin():
        params = {"hotel_id": hotel_id, "rooms": rooms, "first_day": first_day, "days": days}
        await session.execute(
            text(
                "INSERT INTO locations (hotel_id, name, address) "
                "SELECT :hotel_id, 'Sede ' || n, 'Calle ' || n FROM generate_series(1, 3) n"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO room_types (hotel_id, name, included_capacity, max_capacity, base_price) "
                "SELECT :hotel_id, 'Tipo ' || n, 2, 4, 700 + n * 100 FROM generate_series(1, 3) n"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO rooms (hotel_id, location_id, room_type_id, code) "
                "SELECT :hotel_id, "
                "(SELECT id FROM locations WHERE hotel_id = :hotel_id ORDER BY id OFFSET n % 3 LIMIT 1), "
                "(SELECT id FROM room_types WHERE hotel_id = :hotel_id ORDER BY id OFFSET n % 3 LIMIT 1), "
                "'H' || n FROM generate_series(1, :rooms) n"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO seasons (hotel_id, name, start_date, end_date) VALUES "
                "(:hotel_id, 'Temporada A', :first_day, CAST(:first_day AS date) + 20), "
                "(:hotel_id, 'Temporada B', CAST(:first_day AS date) + 30, CAST(:first_day AS date) + 50)"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO season_rates (hotel_id, season_id, room_type_id, price_per_night) "
                "SELECT :hotel_id, s.id, t.id, 1500 FROM seasons s, room_types t "
                "WHERE s.hotel_id = :hotel_id AND t.hotel_id = :hotel_id"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO guests (hotel_id, full_name, phone) VALUES (:hotel_id, 'Huésped', '555')"
            ),
            params,
        )
        await session.execute(
            text(
                "INSERT INTO users (hotel_id, full_name, email, role) "
                "VALUES (:hotel_id, 'Creador', 'creador@hotel.mx', 'manager')"
            ),
            params,
        )
        slots = days // 6
        await session.execute(
            text(
                "INSERT INTO reservations (hotel_id, folio, guest_id, status, deposit_percentage, created_by) "
                "SELECT :hotel_id, 'R-' || r.id || '-' || s, "
                "(SELECT id FROM guests WHERE hotel_id = :hotel_id LIMIT 1), 'confirmed', 50, "
                "(SELECT id FROM users WHERE hotel_id = :hotel_id AND email = 'creador@hotel.mx') "
                "FROM rooms r, generate_series(0, :slots - 1) s WHERE r.hotel_id = :hotel_id"
            ),
            params | {"slots": slots},
        )
        await session.execute(
            text(
                "INSERT INTO reservation_rooms (hotel_id, reservation_id, room_id, check_in_date, "
                "check_out_date, guests_count) "
                "SELECT :hotel_id, v.id, r.id, CAST(:first_day AS date) + split_part(v.folio, '-', 3)::int * 6, "
                "CAST(:first_day AS date) + split_part(v.folio, '-', 3)::int * 6 + 4, 1 "
                "FROM reservations v JOIN rooms r ON r.id = split_part(v.folio, '-', 2)::bigint "
                "WHERE v.hotel_id = :hotel_id"
            ),
            params,
        )


class StatementCounter:
    def __init__(self, engine: AsyncEngine) -> None:
        self.count = 0
        event.listen(engine.sync_engine, "before_cursor_execute", self._count)

    def _count(self, *_: object) -> None:
        self.count += 1


@pytest.mark.perf
async def test_a_hotel_of_30_rooms_and_60_days_answers_fast_with_a_constant_number_of_queries(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    session_factory: SessionFactory,
    app_engine: AsyncEngine,
    hotel_id: int,
):
    first_day = date(2026, 3, 1)
    await _seed_busy_hotel(session_factory, hotel_id, rooms=30, days=60, first_day=first_day)
    params = {
        "check_in": first_day.isoformat(),
        "check_out": (first_day + timedelta(days=60)).isoformat(),
        "guests": 2,
    }
    free_params = params | {"check_in": "2026-03-05", "check_out": "2026-03-06"}
    counter = StatementCounter(app_engine)

    async def timed(url: str, query: dict[str, object]) -> tuple[float, int, httpx.Response]:
        before = counter.count
        started = time.perf_counter()
        response = await client.get(url, params=query, headers=manager_headers)
        elapsed = time.perf_counter() - started
        assert response.status_code == 200, response.text
        return elapsed, counter.count - before, response

    await timed(CALENDAR_URL, params)  # warm-up: connections and compiled statements
    calendar_times, calendar_queries = [], set()
    availability_times, availability_queries = [], set()
    for _ in range(5):
        elapsed, queries, calendar = await timed(CALENDAR_URL, params)
        calendar_times.append(elapsed)
        calendar_queries.add(queries)
        elapsed, queries, availability = await timed(AVAILABILITY_URL, free_params)
        availability_times.append(elapsed)
        availability_queries.add(queries)

    bookings = sum(
        len(room["bookings"])
        for location in calendar.json()["locations"]
        for room in location["rooms"]
    )
    assert bookings == 30 * 10
    print(
        f"calendar median {statistics.median(calendar_times) * 1000:.0f} ms, "
        f"availability median {statistics.median(availability_times) * 1000:.0f} ms, "
        f"queries calendar {calendar_queries} availability {availability_queries}"
    )
    assert statistics.median(calendar_times) < PERFORMANCE_BUDGET_SECONDS
    assert statistics.median(availability_times) < PERFORMANCE_BUDGET_SECONDS

    # The same endpoints on a hotel 6 times smaller run the same number of statements.
    small = await _small_hotel_statements(
        client, manager_headers, session_factory, counter, hotel_id, params, free_params
    )
    assert small == (calendar_queries, availability_queries)


async def _small_hotel_statements(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    session_factory: SessionFactory,
    counter: StatementCounter,
    hotel_id: int,
    params: dict[str, object],
    free_params: dict[str, object],
) -> tuple[set[int], set[int]]:
    async with session_factory() as session, session.begin():
        # Keep only 5 rooms: their reservations go with them.
        await session.execute(
            text(
                "DELETE FROM reservations WHERE hotel_id = :hotel_id AND id NOT IN ("
                "SELECT reservation_id FROM reservation_rooms WHERE room_id IN ("
                "SELECT id FROM rooms WHERE hotel_id = :hotel_id ORDER BY id LIMIT 5))"
            ),
            {"hotel_id": hotel_id},
        )
        await session.execute(
            text(
                "DELETE FROM rooms WHERE hotel_id = :hotel_id AND id NOT IN ("
                "SELECT id FROM rooms WHERE hotel_id = :hotel_id ORDER BY id LIMIT 5)"
            ),
            {"hotel_id": hotel_id},
        )
    results = []
    for url, query in ((CALENDAR_URL, params), (AVAILABILITY_URL, free_params)):
        before = counter.count
        assert (await client.get(url, params=query, headers=headers)).status_code == 200
        results.append({counter.count - before})
    return results[0], results[1]
