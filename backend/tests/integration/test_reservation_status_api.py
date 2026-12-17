"""HU-14: the reservation list and detail, the status history, the rollback and the hold expiration."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from typer.testing import CliRunner

from backend.application.reservations import ExpireHoldsOfActiveHotels
from backend.cli.expire_holds import app as expire_holds_app
from backend.domain.users import UserRole
from backend.infrastructure.database.email_queue import SqlAlchemyActiveHotelDirectory
from backend.infrastructure.database.hotel_reservation_scopes import (
    SqlAlchemyHotelReservationScopeFactory,
)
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
from tests.unit.fakes import FakeClock

RESERVATIONS_URL = "/api/reservaciones"
SHIFTS_URL = "/api/caja/turnos"
Reserve = Callable[..., Awaitable[int]]


def detail_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}"


def rollback_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/regresar-estado"


async def rows(session_factory: async_sessionmaker[AsyncSession], sql: str) -> list[tuple]:
    async with session_factory() as session:
        return [tuple(row) for row in (await session.execute(text(sql))).all()]


async def scalar(session_factory: async_sessionmaker[AsyncSession], sql: str) -> object:
    return (await rows(session_factory, sql))[0][0]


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
            "concept": "deposit",
            "lines": [{"method": "cash", "amount": amount, "amount_received": amount}],
        },
        headers=headers,
    )


async def created(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, **changes: object
) -> int:
    response = await create_reservation(client, headers, *room_ids, **changes)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def expire_holds(
    app_session_factory: async_sessionmaker[AsyncSession], clock: FakeClock, hours: int = 25
) -> int:
    """One pass of the task `hours` after the fake clock, without moving the clock of the API (tokens expire)."""
    runner_clock = FakeClock(clock.now() + timedelta(hours=hours))
    return await ExpireHoldsOfActiveHotels(
        SqlAlchemyActiveHotelDirectory(app_session_factory),
        SqlAlchemyHotelReservationScopeFactory(app_session_factory),
        runner_clock,
    ).run_once()


# --- List ---


async def test_the_list_shows_total_paid_and_balance_of_each_reservation(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, shift: int
):
    reservation_id = await created(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "500")

    response = await client.get(RESERVATIONS_URL, headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["page"]) == (1, 1)
    item = body["items"][0]
    assert item["id"] == reservation_id
    assert item["status"] == "pending_deposit"
    assert item["guest_name"] == NEW_GUEST["full_name"]
    assert (Decimal(item["total"]), Decimal(item["paid_total"])) == (Decimal(2400), Decimal(500))
    assert Decimal(item["balance_due"]) == Decimal(1900)
    assert (item["check_in_date"], item["check_out_date"]) == ("2026-03-10", "2026-03-13")
    assert item["room_codes"] == ["101"]
    assert item["location_names"] == ["Centro"]
    assert item["hold_expires_at"] is not None


async def test_the_list_filters_by_status_dates_location_and_search(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    create_location: CreateLocation,
    create_room_type: CreateRoomType,
    create_room: CreateRoom,
):
    north = await create_location("Norte")
    north_room = await create_room(north, rooms.type_id, "N1")
    march = await created(client, manager_headers, rooms.first)  # 10 to 13 of March, pending
    in_house = await reserve(
        rooms.second, (date(2026, 1, 5), date(2026, 1, 8)), "in_house", folio="R-9001"
    )
    north_stay = await reserve(north_room, (date(2026, 5, 1), date(2026, 5, 3)), "confirmed")

    async def ids(**params: object) -> set[int]:
        response = await client.get(RESERVATIONS_URL, params=params, headers=manager_headers)  # type: ignore[arg-type]
        assert response.status_code == 200, response.text
        return {item["id"] for item in response.json()["items"]}

    assert await ids() == {march, in_house, north_stay}
    assert await ids(status="in_house") == {in_house}
    assert await ids(status=["in_house", "confirmed"]) == {in_house, north_stay}
    assert await ids(date_from="2026-03-12", date_to="2026-03-20") == {march}
    assert await ids(date_from="2026-03-13") == {north_stay}  # the check-out day is free
    assert await ids(date_to="2026-03-10") == {march, in_house}
    assert await ids(location_id=north) == {north_stay}
    assert await ids(status="confirmed", location_id=north) == {north_stay}
    assert await ids(q="r-9001") == {in_house}
    assert await ids(q="jose munoz") == {march}  # without accents, case and order
    assert await ids(q="MUÑOZ") == {march}
    assert await ids(q="Huésped") == {in_house, north_stay}
    assert await ids(q="no existe") == set()
    assert await ids(q="100%") == set()  # the wildcards are plain characters


async def test_the_list_paginates_and_sorts(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, reserve: Reserve
):
    first = await reserve(rooms.first, (date(2026, 2, 1), date(2026, 2, 3)), "confirmed")
    second = await reserve(rooms.first, (date(2026, 2, 5), date(2026, 2, 7)), "confirmed")
    third = await reserve(rooms.first, (date(2026, 2, 9), date(2026, 2, 11)), "confirmed")

    page_one = await client.get(
        RESERVATIONS_URL, params={"page_size": 2, "sort": "check_in"}, headers=manager_headers
    )
    page_two = await client.get(
        RESERVATIONS_URL,
        params={"page_size": 2, "page": 2, "sort": "check_in"},
        headers=manager_headers,
    )
    ascending = await client.get(
        RESERVATIONS_URL,
        params={"sort": "check_in", "descending": "false"},
        headers=manager_headers,
    )

    assert page_one.json()["total"] == 3
    assert [item["id"] for item in page_one.json()["items"]] == [third, second]
    assert [item["id"] for item in page_two.json()["items"]] == [first]
    assert [item["id"] for item in ascending.json()["items"]] == [first, second, third]


async def test_the_list_refuses_an_inverted_date_range(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.get(
        RESERVATIONS_URL,
        params={"date_from": "2026-03-10", "date_to": "2026-03-01"},
        headers=manager_headers,
    )

    assert response.status_code == 422
    assert "date_to" in response.json()["details"]


# --- Detail ---


async def test_the_detail_has_rooms_nights_account_payments_and_the_allowed_actions(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, shift: int
):
    reservation_id = await created(client, manager_headers, rooms.first)

    pending = (await client.get(detail_url(reservation_id), headers=manager_headers)).json()

    assert pending["status"] == "pending_deposit"
    assert pending["guest_name"] == NEW_GUEST["full_name"]
    assert pending["hotel_timezone"] == "America/Mexico_City"
    assert pending["allowed_actions"] == ["register_payment", "modify", "cancel"]
    assert pending["hold_expires_at"] is not None
    room = pending["rooms"][0]
    assert (room["room_code"], room["room_type_name"], room["location_name"]) == (
        "101",
        "Doble",
        "Centro",
    )
    assert [night["night"] for night in room["nights"]] == [
        "2026-03-10",
        "2026-03-11",
        "2026-03-12",
    ]
    assert Decimal(room["nights"][0]["room_rate"]) == Decimal(800)
    assert Decimal(room["total"]) == Decimal(2400)
    assert Decimal(pending["account"]["deposit_required"]) == Decimal(1200)
    assert pending["payments"] == []

    await pay(client, manager_headers, reservation_id, "1200")
    confirmed = (await client.get(detail_url(reservation_id), headers=manager_headers)).json()

    assert confirmed["status"] == "confirmed"
    assert confirmed["hold_expires_at"] is None
    # Check-in is offered from the check-in day on (HU-18); the stay starts 2026-03-10, the clock says 2026-01-01.
    assert "check_in" not in confirmed["allowed_actions"]
    assert "rollback_status" in confirmed["allowed_actions"]
    assert confirmed["rollback_target"] == "pending_deposit"
    assert pending["rollback_target"] is None
    assert Decimal(confirmed["account"]["paid_total"]) == Decimal(1200)
    payment = confirmed["payments"][0]
    assert (payment["receipt_number"], payment["methods"]) == ("C-000001", ["cash"])
    assert Decimal(payment["total"]) == Decimal(1200)


async def test_a_fully_paid_reservation_does_not_offer_to_register_payments(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms, shift: int
):
    reservation_id = await created(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "2400")

    detail = (await client.get(detail_url(reservation_id), headers=manager_headers)).json()

    assert "register_payment" not in detail["allowed_actions"]


async def test_a_missing_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    for suffix in ("", "/historial", "/correos"):
        response = await client.get(f"{RESERVATIONS_URL}/999{suffix}", headers=manager_headers)
        assert response.status_code == 404
    response = await client.post(
        rollback_url(999),
        json={"to_status": "confirmed", "reason": "x", "confirmed": True},
        headers=manager_headers,
    )
    assert response.status_code == 404


# --- Rollback ---


async def roll_back(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    to_status: str,
    reason: str | None = "Se marcó por error",
    confirmed: bool = True,
) -> httpx.Response:
    return await client.post(
        rollback_url(reservation_id),
        json={"to_status": to_status, "reason": reason, "confirmed": confirmed},
        headers=headers,
    )


async def test_in_house_goes_back_to_confirmed_with_the_history_and_the_audit_log(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await reserve(rooms.first, status="in_house")
    await rows(session_factory, "SELECT 1")
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservations SET actual_check_in_at = now() WHERE id = :id"),
            {"id": reservation_id},
        )
        # The stay starts today (the clock is 2026-01-01), so the check-in is offered again.
        await session.execute(
            text(
                "UPDATE reservation_rooms SET check_in_date = '2026-01-01', "
                "check_out_date = '2026-01-04' WHERE reservation_id = :id"
            ),
            {"id": reservation_id},
        )

    response = await roll_back(client, manager_headers, reservation_id, "confirmed")

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "confirmed"
    assert "check_in" in response.json()["allowed_actions"]
    assert await scalar(session_factory, "SELECT actual_check_in_at FROM reservations") is None
    history = (
        await client.get(f"{detail_url(reservation_id)}/historial", headers=manager_headers)
    ).json()
    rollback = history[-1]
    assert (rollback["from_status"], rollback["to_status"]) == ("in_house", "confirmed")
    assert rollback["is_rollback"] is True
    assert rollback["reason"] == "Se marcó por error"
    assert rollback["changed_by_name"] == "Gerente Uno"
    assert rollback["is_system"] is False
    audit = await rows(
        session_factory,
        "SELECT user_id, old_values, new_values FROM audit_logs "
        "WHERE action = 'reservation_status_rolled_back'",
    )
    assert len(audit) == 1
    assert audit[0][1] == {"status": "in_house"}
    assert audit[0][2] == {"status": "confirmed", "reason": "Se marcó por error"}


async def test_back_to_pending_clears_the_confirmation_and_starts_a_new_hold(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await created(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    assert await scalar(session_factory, "SELECT confirmed_at FROM reservations") is not None

    response = await roll_back(client, manager_headers, reservation_id, "pending_deposit")

    # The deposit is still paid: there is no hold that could cancel it by itself.
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "pending_deposit"
    assert response.json()["hold_expires_at"] is None
    assert response.json()["confirmed_at"] is None


async def test_back_to_pending_without_the_deposit_gets_a_hold_from_now(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    clock: FakeClock,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await created(client, manager_headers, rooms.first)
    await pay(client, manager_headers, reservation_id, "1200")
    async with session_factory() as session, session.begin():  # the paid amount no longer covers it
        await session.execute(text("UPDATE payment_lines SET amount = 100, amount_received = 100"))

    response = await roll_back(client, manager_headers, reservation_id, "pending_deposit")

    assert response.status_code == 200, response.text
    expected = (clock.now() + timedelta(hours=24)).isoformat().replace("+00:00", "Z")
    assert response.json()["hold_expires_at"] == expected


@pytest.mark.parametrize(
    ("status", "target"),
    [
        ("in_house", "pending_deposit"),
        ("confirmed", "in_house"),
        ("pending_deposit", "pending_deposit"),
        ("cancelled", "confirmed"),
        ("no_show", "confirmed"),
    ],
)
async def test_only_the_immediate_previous_status_is_accepted(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: async_sessionmaker[AsyncSession],
    status: str,
    target: str,
):
    reservation_id = await reserve(rooms.first, status=status)

    response = await roll_back(client, manager_headers, reservation_id, target)

    assert response.status_code == 409
    assert response.json()["code"] == "invalid_status_rollback"
    assert await scalar(session_factory, "SELECT status::text FROM reservations") == status
    assert await scalar(session_factory, "SELECT count(*) FROM reservation_status_history") == 0


@pytest.mark.parametrize("reason", [None, "", "   "])
async def test_the_rollback_needs_a_reason(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    reason: str | None,
):
    reservation_id = await reserve(rooms.first, status="in_house")

    response = await roll_back(client, manager_headers, reservation_id, "confirmed", reason)

    assert response.status_code == 422
    assert response.json()["details"]["reason"] == ["Escribe el motivo del regreso de estado"]


async def test_the_rollback_needs_the_explicit_confirmation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    reserve: Reserve,
    session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await reserve(rooms.first, status="in_house")

    response = await roll_back(
        client, manager_headers, reservation_id, "confirmed", confirmed=False
    )

    assert response.status_code == 422
    assert "confirmed" in response.json()["details"]
    assert await scalar(session_factory, "SELECT status::text FROM reservations") == "in_house"


# --- Hold expiration ---


async def test_an_expired_hold_releases_the_rooms_and_cancels_as_the_system_without_email(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
):
    expiring = await created(client, manager_headers, rooms.first)
    other = await created(client, manager_headers, rooms.second)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservations SET hold_expires_at = :later WHERE id = :id"),
            {"id": other, "later": clock.now() + timedelta(days=5)},
        )
    emails_before = await scalar(session_factory, "SELECT count(*) FROM email_notifications")

    assert await expire_holds(app_session_factory, clock) == 1

    cancelled = await rows(
        session_factory,
        "SELECT status::text, cancellation_type::text, cancelled_at IS NOT NULL "
        f"FROM reservations WHERE id = {expiring}",
    )
    assert cancelled == [("cancelled", "hold_expired", True)]
    assert await rows(
        session_factory,
        f"SELECT released_at IS NOT NULL FROM reservation_rooms WHERE reservation_id = {expiring}",
    ) == [(True,)]
    assert (
        await scalar(session_factory, f"SELECT status::text FROM reservations WHERE id = {other}")
        == "pending_deposit"
    )
    assert await rows(
        session_factory,
        f"SELECT released_at IS NULL FROM reservation_rooms WHERE reservation_id = {other}",
    ) == [(True,)]
    assert (
        await scalar(session_factory, "SELECT count(*) FROM email_notifications") == emails_before
    )
    audit = await rows(
        session_factory,
        "SELECT user_id, platform_user_id, new_values FROM audit_logs "
        f"WHERE action = 'reservation_hold_expired' AND entity_id = {expiring}",
    )
    assert len(audit) == 1
    assert audit[0][:2] == (None, None)
    assert audit[0][2]["cancellation_type"] == "hold_expired"

    history = (
        await client.get(f"{detail_url(expiring)}/historial", headers=manager_headers)
    ).json()
    assert [change["to_status"] for change in history] == ["pending_deposit", "cancelled"]
    system_change = history[-1]
    assert system_change["is_system"] is True
    assert system_change["changed_by_id"] is None
    assert system_change["is_rollback"] is False
    assert system_change["reason"] == "Venció el apartado sin anticipo"
    detail = (await client.get(detail_url(expiring), headers=manager_headers)).json()
    assert (detail["status"], detail["cancellation_type"]) == ("cancelled", "hold_expired")
    assert detail["allowed_actions"] == []
    assert detail["rooms"][0]["released_at"] is not None


async def test_the_released_rooms_can_be_booked_again_and_the_task_is_idempotent(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    app_session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
):
    await created(client, manager_headers, rooms.first)

    assert await expire_holds(app_session_factory, clock) == 1
    assert await expire_holds(app_session_factory, clock) == 0

    again = await create_reservation(client, manager_headers, rooms.first)
    assert again.status_code == 201


async def test_the_task_does_not_touch_confirmed_reservations_or_the_hold_of_the_future(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
):
    paid = await created(client, manager_headers, rooms.first)
    await pay(client, manager_headers, paid, "1200")
    waiting = await created(client, manager_headers, rooms.second)

    assert await expire_holds(app_session_factory, clock, hours=2) == 0
    assert await expire_holds(app_session_factory, clock, hours=25) == 1

    statuses = dict(await rows(session_factory, "SELECT id, status::text FROM reservations"))
    assert statuses == {paid: "confirmed", waiting: "cancelled"}


async def test_the_task_skips_a_reservation_that_a_payment_is_charging(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
    hotel_id: int,
):
    reservation_id = await created(client, manager_headers, rooms.first)

    # A payment holds the row lock (FOR UPDATE) while the task runs: the task does not wait for it.
    async with app_session_factory() as charging, charging.begin():
        await charging.execute(
            text("SELECT set_config('app.hotel_id', :hotel_id, true)"), {"hotel_id": str(hotel_id)}
        )
        await charging.execute(
            text("SELECT id FROM reservations WHERE id = :id FOR UPDATE"), {"id": reservation_id}
        )
        expired = await asyncio.wait_for(expire_holds(app_session_factory, clock), timeout=10)

    assert expired == 0
    assert (
        await scalar(session_factory, "SELECT status::text FROM reservations") == "pending_deposit"
    )
    assert await expire_holds(app_session_factory, clock) == 1


async def test_a_payment_after_the_expiration_is_refused_and_one_before_it_wins(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
):
    expired = await created(client, manager_headers, rooms.first)
    await expire_holds(app_session_factory, clock)

    late = await pay(client, manager_headers, expired, "100")

    assert late.status_code == 409
    assert late.json()["code"] == "reservation_not_payable"
    assert await scalar(session_factory, "SELECT count(*) FROM payments") == 0


async def test_the_task_only_touches_the_hotel_of_each_scope(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    two_hotels: TwoHotels,
    app_session_factory: async_sessionmaker[AsyncSession],
    session_factory: async_sessionmaker[AsyncSession],
    clock: FakeClock,
    hotel_id: int,
):
    await created(client, manager_headers, rooms.first)
    runner = ExpireHoldsOfActiveHotels(
        SqlAlchemyActiveHotelDirectory(app_session_factory),
        SqlAlchemyHotelReservationScopeFactory(app_session_factory),
        FakeClock(clock.now() + timedelta(hours=25)),
    )

    assert await runner.run_for_hotel(two_hotels.a.hotel_id) == 0
    assert (
        await scalar(session_factory, "SELECT status::text FROM reservations") == "pending_deposit"
    )
    assert await runner.run_for_hotel(hotel_id) == 1


async def test_the_command_expires_the_holds_of_one_hotel(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
):
    reservation_id = await created(client, manager_headers, rooms.first)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservations SET hold_expires_at = now() - interval '1 hour'")
        )

    result = await asyncio.to_thread(
        CliRunner().invoke, expire_holds_app, ["--hotel-id", str(hotel_id)]
    )

    assert result.exit_code == 0, result.output
    assert "canceladas por apartado vencido: 1" in result.output
    assert (
        await scalar(
            session_factory, f"SELECT status::text FROM reservations WHERE id = {reservation_id}"
        )
        == "cancelled"
    )


# --- Permissions and tenancy ---


async def test_receptionists_see_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    manager_headers: dict[str, str],
    rooms: Rooms,
):
    reservation_id = await created(client, manager_headers, rooms.first)
    location = await create_location("Sucursal Sur")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await client.get(RESERVATIONS_URL, headers=receptionist)).status_code == 200
    assert (await client.get(detail_url(reservation_id), headers=receptionist)).status_code == 200
    for method, url in (
        ("GET", RESERVATIONS_URL),
        ("GET", detail_url(reservation_id)),
        ("GET", f"{detail_url(reservation_id)}/historial"),
        ("POST", rollback_url(reservation_id)),
    ):
        response = await client.request(method, url, headers=housekeeping)
        assert response.status_code == 403, (method, url)
    for method, url in (
        ("GET", RESERVATIONS_URL),
        ("GET", detail_url(1)),
        ("POST", rollback_url(1)),
    ):
        assert (await client.request(method, url)).status_code == 401


async def test_another_hotel_sees_nothing_of_the_reservations(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: async_sessionmaker[AsyncSession],
    two_hotels: TwoHotels,
):
    reservation_id = await created(client, manager_headers, rooms.first)
    other = bearer_header(two_hotels.a.manager.token)

    listing = await client.get(RESERVATIONS_URL, headers=other)
    assert listing.json()["total"] == 0
    assert (await client.get(detail_url(reservation_id), headers=other)).status_code == 404
    assert (
        await client.get(f"{detail_url(reservation_id)}/historial", headers=other)
    ).status_code == 404
    response = await roll_back(client, other, reservation_id, "confirmed")
    assert response.status_code == 404
