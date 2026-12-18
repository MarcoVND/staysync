"""HU-23: cash cut (POST /api/caja/turnos/{id}/cerrar), shift detail and cuts history."""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header

SHIFTS_URL = "/api/caja/turnos"
CURRENT_SHIFT_URL = "/api/caja/turno-actual"


def close_url(shift_id: int) -> str:
    return f"{SHIFTS_URL}/{shift_id}/cerrar"


def detail_url(shift_id: int) -> str:
    return f"{SHIFTS_URL}/{shift_id}"


def payments_url(reservation_id: int) -> str:
    return f"/api/reservaciones/{reservation_id}/pagos"


async def open_shift(
    client: httpx.AsyncClient, headers: dict[str, str], location_id: int, opening_float: str = "500"
) -> int:
    response = await client.post(
        SHIFTS_URL,
        json={"location_id": location_id, "opening_float": opening_float},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def pay(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    concept: str,
    *lines: dict[str, object],
) -> httpx.Response:
    return await client.post(
        payments_url(reservation_id),
        json={"concept": concept, "lines": list(lines)},
        headers=headers,
    )


def cash(amount: str) -> dict[str, object]:
    return {"method": "cash", "amount": amount, "amount_received": amount}


def transfer(amount: str) -> dict[str, object]:
    return {"method": "transfer", "amount": amount, "reference": "SPEI-1"}


def terminal(amount: str) -> dict[str, object]:
    return {"method": "card_terminal", "amount": amount, "reference": "AUTH-9"}


async def close_shift(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    shift_id: int,
    counted_cash: object,
    notes: str | None = None,
) -> httpx.Response:
    body: dict[str, object] = {"counted_cash": counted_cash}
    if notes is not None:
        body["notes"] = notes
    return await client.post(close_url(shift_id), json=body, headers=headers)


@pytest.fixture
async def location_id(create_location: CreateLocation) -> int:
    return await create_location("Sucursal Centro")


@pytest.fixture
async def reservation_id(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
) -> int:
    response = await create_reservation(client, manager_headers, rooms.first)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


@pytest.fixture
async def receptionist_headers(
    client: httpx.AsyncClient, create_user: CreateUser, location_id: int
) -> dict[str, str]:
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    return bearer(await login(client, "recepcion@hotel.mx"))


@pytest.fixture
async def shift_with_payments(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    location_id: int,
) -> int:
    """Float 500 and 700 collected: a deposit (cash 300 + transfer 200) and a balance (terminal 100, cash 100)."""
    shift_id = await open_shift(client, manager_headers, location_id, "500")
    assert (
        await pay(client, manager_headers, reservation_id, "deposit", cash("300"), transfer("200"))
    ).status_code == 201
    assert (
        await pay(client, manager_headers, reservation_id, "balance", terminal("100"), cash("100"))
    ).status_code == 201
    return shift_id


async def insert_closed_shift(
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    user_id: int,
    location_id: int,
    closed_at: datetime,
    counted_cash: str = "100",
) -> int:
    async with session_factory() as session, session.begin():
        return int(
            (
                await session.execute(
                    text(
                        "INSERT INTO cash_shifts (hotel_id, user_id, location_id, opening_float, "
                        "opened_at, counted_cash, closed_at) VALUES (:hotel_id, :user_id, "
                        ":location_id, 100, :opened_at, :counted_cash, :closed_at) RETURNING id"
                    ),
                    {
                        "hotel_id": hotel_id,
                        "user_id": user_id,
                        "location_id": location_id,
                        "opened_at": closed_at.replace(hour=1),
                        "counted_cash": Decimal(counted_cash),
                        "closed_at": closed_at,
                    },
                )
            ).scalar_one()
        )


# --- Closing ---


@pytest.mark.parametrize(
    ("counted", "difference"), [("900", "0.00"), ("950.50", "50.50"), ("899.99", "-0.01")]
)
async def test_closing_answers_the_final_summary_with_the_difference(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    counted: str,
    difference: str,
):
    response = await close_shift(client, manager_headers, shift_with_payments, counted, "Todo bien")

    assert response.status_code == 200, response.text
    body = response.json()
    summary = body["summary"]
    assert Decimal(summary["opening_float"]) == 500
    assert Decimal(summary["cash_total"]) == 400
    assert Decimal(summary["transfer_total"]) == 200
    assert Decimal(summary["terminal_total"]) == 100
    assert Decimal(summary["total_collected"]) == 700
    assert Decimal(summary["expected_cash"]) == 900  # float + cash
    assert Decimal(summary["counted_cash"]) == Decimal(counted)
    assert Decimal(summary["cash_difference"]) == Decimal(difference)
    assert body["shift"]["closed_at"].startswith("2026-01-01T08:00:00")
    assert body["shift"]["notes"] == "Todo bien"
    assert [payment["concept"] for payment in body["payments"]] == ["deposit", "balance"]
    assert [Decimal(payment["total"]) for payment in body["payments"]] == [500, 200]
    assert all(payment["folio"].startswith("R-") for payment in body["payments"])
    assert (await client.get(CURRENT_SHIFT_URL, headers=manager_headers)).json() is None


async def test_a_manager_cannot_close_the_shift_of_another_user(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    receptionist_headers: dict[str, str],
    location_id: int,
):
    shift_id = await open_shift(client, receptionist_headers, location_id)

    response = await close_shift(client, manager_headers, shift_id, "100")

    assert response.status_code == 403
    assert (await client.get(CURRENT_SHIFT_URL, headers=receptionist_headers)).json() is not None


async def test_closing_twice_is_a_409(
    client: httpx.AsyncClient, manager_headers: dict[str, str], shift_with_payments: int
):
    assert (
        await close_shift(client, manager_headers, shift_with_payments, "900")
    ).status_code == 200

    response = await close_shift(client, manager_headers, shift_with_payments, "1")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "cash_shift_already_closed"
    assert body["message"] == "El turno de caja ya está cerrado"


@pytest.mark.parametrize("counted", ["-1", "10.999", "1e12"])
async def test_a_wrong_counted_cash_is_a_422_and_the_shift_stays_open(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    counted: str,
):
    response = await close_shift(client, manager_headers, shift_with_payments, counted)

    assert response.status_code == 422
    assert "counted_cash" in response.json()["details"]
    assert (await client.get(CURRENT_SHIFT_URL, headers=manager_headers)).json() is not None


async def test_the_counted_cash_is_required(
    client: httpx.AsyncClient, manager_headers: dict[str, str], shift_with_payments: int
):
    response = await client.post(close_url(shift_with_payments), json={}, headers=manager_headers)

    assert response.status_code == 422
    assert "counted_cash" in response.json()["details"]


async def test_an_unknown_shift_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await close_shift(client, manager_headers, 9999, "1")).status_code == 404


async def test_a_closed_shift_takes_no_payments(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    reservation_id: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await close_shift(client, manager_headers, shift_with_payments, "900")

    response = await pay(client, manager_headers, reservation_id, "balance", cash("50"))

    assert response.status_code == 409
    assert response.json()["code"] == "no_open_shift"
    async with session_factory() as session:
        count = await session.scalar(
            text("SELECT count(*) FROM payments WHERE cash_shift_id = :id"),
            {"id": shift_with_payments},
        )
    assert count == 2
    detail = (await client.get(detail_url(shift_with_payments), headers=manager_headers)).json()
    assert Decimal(detail["summary"]["total_collected"]) == 700


async def test_a_payment_racing_the_cut_is_either_in_it_or_refused(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    reservation_id: int,
):
    paid, closed = await asyncio.gather(
        pay(client, manager_headers, reservation_id, "balance", cash("50")),
        close_shift(client, manager_headers, shift_with_payments, "900"),
    )

    assert closed.status_code == 200
    assert paid.status_code in (201, 409)
    detail = (await client.get(detail_url(shift_with_payments), headers=manager_headers)).json()
    expected_payments = 3 if paid.status_code == 201 else 2
    assert len(detail["payments"]) == expected_payments
    # The summary of the cut never misses a payment of the shift.
    assert Decimal(detail["summary"]["total_collected"]) == sum(
        Decimal(payment["total"]) for payment in detail["payments"]
    )


async def test_a_new_shift_can_be_opened_after_the_cut(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    location_id: int,
):
    await close_shift(client, manager_headers, shift_with_payments, "900")

    assert await open_shift(client, manager_headers, location_id) != shift_with_payments


async def test_the_cut_is_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    shift_with_payments: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await close_shift(client, manager_headers, shift_with_payments, "890", "Faltan 10")

    async with session_factory() as session:
        row = (
            await session.execute(
                text(
                    "SELECT action, entity_type, entity_id, new_values FROM audit_logs "
                    "WHERE action = 'cash_shift_closed'"
                )
            )
        ).one()
    assert tuple(row)[:3] == ("cash_shift_closed", "cash_shift", shift_with_payments)
    values = row.new_values
    assert (values["counted_cash"], values["expected_cash"], values["cash_difference"]) == (
        "890.00",
        "900.00",
        "-10.00",
    )
    assert values["notes"] == "Faltan 10"


# --- Detail ---


async def test_the_open_shift_detail_lists_its_payments_and_the_running_totals(
    client: httpx.AsyncClient, manager_headers: dict[str, str], shift_with_payments: int
):
    response = await client.get(detail_url(shift_with_payments), headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["shift"]["closed_at"] is None
    assert body["summary"]["counted_cash"] is None
    assert body["summary"]["cash_difference"] is None
    assert Decimal(body["summary"]["expected_cash"]) == 900
    first = body["payments"][0]
    assert first["receipt_number"] == "C-000001"
    assert first["created_at"].startswith("2026-01-01T08:00:00")
    assert [(line["method"], Decimal(line["amount"])) for line in first["lines"]] == [
        ("cash", 300),
        ("transfer", 200),
    ]


async def test_a_receptionist_reads_only_their_own_shift_detail(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    receptionist_headers: dict[str, str],
    location_id: int,
):
    manager_shift = await open_shift(client, manager_headers, location_id)
    own_shift = await open_shift(client, receptionist_headers, location_id)

    assert (
        await client.get(detail_url(own_shift), headers=receptionist_headers)
    ).status_code == 200
    assert (
        await client.get(detail_url(manager_shift), headers=receptionist_headers)
    ).status_code == 403
    assert (await client.get(detail_url(own_shift), headers=manager_headers)).status_code == 200


# --- History ---


async def test_the_receptionist_history_has_only_their_cuts_and_the_manager_all(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    receptionist_headers: dict[str, str],
    location_id: int,
):
    manager_shift = await open_shift(client, manager_headers, location_id)
    assert (await close_shift(client, manager_headers, manager_shift, "500")).status_code == 200
    own_shift = await open_shift(client, receptionist_headers, location_id)
    assert (await close_shift(client, receptionist_headers, own_shift, "450")).status_code == 200
    # An open shift is not a cut yet.
    await open_shift(client, manager_headers, location_id)

    mine = (await client.get(SHIFTS_URL, headers=receptionist_headers)).json()
    forced = await client.get(SHIFTS_URL, params={"user_id": 1}, headers=receptionist_headers)
    everything = (await client.get(SHIFTS_URL, headers=manager_headers)).json()

    assert [cut["shift_id"] for cut in mine["items"]] == [own_shift]
    assert mine["items"][0]["user_name"] == "Rosa"
    assert mine["items"][0]["location_name"] == "Sucursal Centro"
    assert Decimal(mine["items"][0]["summary"]["cash_difference"]) == -50
    assert [cut["shift_id"] for cut in forced.json()["items"]] == [own_shift]
    assert [cut["shift_id"] for cut in everything["items"]] == [own_shift, manager_shift]
    assert (everything["total"], everything["page"]) == (2, 1)


async def test_the_manager_filters_by_user_location_and_closing_day(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    manager_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
):
    rosa = await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    luis = await create_user(email="luis@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Luis")
    centro, playa = await create_location("Centro"), await create_location("Playa")
    # The hotel is in America/Mexico_City (UTC-6): 03:00 UTC of the 3rd is still the 2nd there.
    on_2nd = await insert_closed_shift(
        session_factory, hotel_id, rosa, centro, datetime(2026, 1, 3, 3, 0, tzinfo=UTC)
    )
    on_3rd = await insert_closed_shift(
        session_factory, hotel_id, luis, playa, datetime(2026, 1, 3, 15, 0, tzinfo=UTC)
    )
    on_5th = await insert_closed_shift(
        session_factory, hotel_id, rosa, playa, datetime(2026, 1, 5, 15, 0, tzinfo=UTC)
    )

    async def ids(**params: object) -> list[int]:
        response = await client.get(SHIFTS_URL, params=params, headers=manager_headers)
        assert response.status_code == 200, response.text
        return [cut["shift_id"] for cut in response.json()["items"]]

    assert await ids() == [on_5th, on_3rd, on_2nd]
    assert await ids(user_id=rosa) == [on_5th, on_2nd]
    assert await ids(location_id=playa) == [on_5th, on_3rd]
    assert await ids(user_id=rosa, location_id=playa) == [on_5th]
    assert await ids(**{"from": "2026-01-03"}) == [on_5th, on_3rd]
    assert await ids(to="2026-01-02") == [on_2nd]
    assert await ids(**{"from": "2026-01-02", "to": "2026-01-03"}) == [on_3rd, on_2nd]


async def test_the_history_is_paginated(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    manager_headers: dict[str, str],
    session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
):
    user_id = await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST)
    location = await create_location()
    for day in range(1, 4):
        await insert_closed_shift(
            session_factory, hotel_id, user_id, location, datetime(2026, 1, day, 15, tzinfo=UTC)
        )

    page = (
        await client.get(SHIFTS_URL, params={"page": 2, "page_size": 2}, headers=manager_headers)
    ).json()

    assert (page["total"], page["page"], page["page_size"], len(page["items"])) == (3, 2, 2, 1)


async def test_inverted_dates_are_a_422(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    response = await client.get(
        SHIFTS_URL, params={"from": "2026-01-05", "to": "2026-01-01"}, headers=manager_headers
    )

    assert response.status_code == 422
    assert "to" in response.json()["details"]


# --- Permissions and tenancy ---


async def test_housekeeping_has_no_access_to_the_cuts(
    client: httpx.AsyncClient, create_user: CreateUser, location_id: int
):
    await create_user(
        email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id
    )
    headers = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await client.get(SHIFTS_URL, headers=headers)).status_code == 403
    assert (await client.get(detail_url(1), headers=headers)).status_code == 403
    assert (await close_shift(client, headers, 1, "1")).status_code == 403


async def test_the_cuts_require_a_session(client: httpx.AsyncClient):
    assert (await client.get(SHIFTS_URL)).status_code == 401
    assert (await client.get(detail_url(1))).status_code == 401
    assert (await close_shift(client, {}, 1, "1")).status_code == 401


async def test_the_shifts_of_one_hotel_do_not_exist_for_the_other(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    headers_a = bearer_header(two_hotels.a.manager.token)
    headers_b = bearer_header(two_hotels.b.manager.token)
    shift_a = await open_shift(client, headers_a, two_hotels.a.location_id)
    assert (await close_shift(client, headers_a, shift_a, "500")).status_code == 200

    assert (await client.get(detail_url(shift_a), headers=headers_b)).status_code == 404
    assert (await close_shift(client, headers_b, shift_a, "1")).status_code == 404
    history_b = await client.get(SHIFTS_URL, headers=headers_b)
    assert history_b.json()["items"] == []
    assert (await client.get(SHIFTS_URL, headers=headers_a)).json()["total"] == 1
    assert (
        await client.get(SHIFTS_URL, params={"user_id": two_hotels.a.manager.id}, headers=headers_b)
    ).json()["items"] == []
