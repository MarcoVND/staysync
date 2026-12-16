"""HU-22: open the cash shift (/api/caja/turnos) and read the current one (/api/caja/turno-actual)."""

import asyncio
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, bearer, login
from tests.integration.tenancy import TwoHotels, bearer_header

SHIFTS_URL = "/api/caja/turnos"
CURRENT_SHIFT_URL = "/api/caja/turno-actual"


async def open_shift(
    client: httpx.AsyncClient, headers: dict[str, str], location_id: int, opening_float: object
) -> httpx.Response:
    return await client.post(
        SHIFTS_URL,
        json={"location_id": location_id, "opening_float": opening_float},
        headers=headers,
    )


@pytest.fixture
async def location_id(create_location: CreateLocation) -> int:
    return await create_location()


async def test_opening_a_shift_returns_it_and_it_becomes_the_current_one(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int
):
    response = await open_shift(client, manager_headers, location_id, "1500")

    assert response.status_code == 201, response.text
    shift = response.json()
    assert Decimal(shift["opening_float"]) == Decimal("1500.00")
    assert shift["location_id"] == location_id
    assert shift["location_name"] == "Centro"
    assert shift["opened_at"].startswith("2026-01-01T08:00:00")
    assert shift["closed_at"] is None
    current = await client.get(CURRENT_SHIFT_URL, headers=manager_headers)
    assert current.status_code == 200
    assert current.json() == shift


async def test_without_a_shift_the_current_shift_is_null(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await client.get(CURRENT_SHIFT_URL, headers=manager_headers)

    assert response.status_code == 200
    assert response.json() is None


async def test_a_zero_float_is_allowed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int
):
    assert (await open_shift(client, manager_headers, location_id, 0)).status_code == 201


@pytest.mark.parametrize("amount", ["-0.01", "10.999", "1e12"])
async def test_a_wrong_float_is_a_422_next_to_its_field(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int, amount: str
):
    response = await open_shift(client, manager_headers, location_id, amount)

    assert response.status_code == 422
    assert "opening_float" in response.json()["details"]


async def test_a_missing_float_is_a_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int
):
    response = await client.post(
        SHIFTS_URL, json={"location_id": location_id}, headers=manager_headers
    )

    assert response.status_code == 422
    assert "opening_float" in response.json()["details"]


async def test_an_unknown_location_is_a_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    response = await open_shift(client, manager_headers, 9999, "100")

    assert response.status_code == 422
    assert response.json()["details"] == {"location_id": ["El registro indicado no existe"]}


async def test_an_inactive_location_is_a_422_in_spanish(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    location_id: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE locations SET is_active = false WHERE id = :id"), {"id": location_id}
        )

    response = await open_shift(client, manager_headers, location_id, "100")

    assert response.status_code == 422
    assert response.json()["details"] == {"location_id": ["La locación está desactivada"]}


async def test_a_location_of_another_hotel_is_refused(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    response = await open_shift(
        client, bearer_header(two_hotels.a.manager.token), two_hotels.b.location_id, "100"
    )

    assert response.status_code == 422
    assert two_hotels.b.location_name not in response.text


async def test_a_second_shift_is_a_409_carrying_the_open_one(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int
):
    first = (await open_shift(client, manager_headers, location_id, "1500")).json()

    response = await open_shift(client, manager_headers, location_id, "200")

    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "cash_shift_already_open"
    assert body["message"] == "Ya tienes un turno de caja abierto"
    assert body["details"]["shift"] == first


async def test_two_simultaneous_openings_of_the_same_user_one_wins_and_one_is_a_409(
    client: httpx.AsyncClient, manager_headers: dict[str, str], location_id: int
):
    responses = await asyncio.gather(
        *(open_shift(client, manager_headers, location_id, str(amount)) for amount in (100, 200))
    )

    assert sorted(response.status_code for response in responses) == [201, 409]
    winner = next(response for response in responses if response.status_code == 201).json()
    loser = next(response for response in responses if response.status_code == 409).json()
    assert loser["details"]["shift"] == winner
    current = await client.get(CURRENT_SHIFT_URL, headers=manager_headers)
    assert current.json() == winner


async def test_each_user_has_their_own_shift(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    manager_headers: dict[str, str],
    location_id: int,
):
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    receptionist_headers = bearer(await login(client, "recepcion@hotel.mx"))

    assert (await open_shift(client, manager_headers, location_id, "100")).status_code == 201
    assert (await client.get(CURRENT_SHIFT_URL, headers=receptionist_headers)).json() is None
    assert (await open_shift(client, receptionist_headers, location_id, "300")).status_code == 201
    mine = (await client.get(CURRENT_SHIFT_URL, headers=receptionist_headers)).json()
    assert Decimal(mine["opening_float"]) == Decimal("300.00")


async def test_the_opening_is_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    location_id: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    shift = (await open_shift(client, manager_headers, location_id, "1500")).json()

    async with session_factory() as session:
        row = (
            await session.execute(
                text(
                    "SELECT action, entity_type, entity_id FROM audit_logs "
                    "WHERE action = 'cash_shift_opened'"
                )
            )
        ).one()
    assert tuple(row) == ("cash_shift_opened", "cash_shift", shift["id"])


async def test_housekeeping_has_no_cash_register(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    location_id: int,
):
    await create_user(
        email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location_id
    )
    headers = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await open_shift(client, headers, location_id, "100")).status_code == 403
    assert (await client.get(CURRENT_SHIFT_URL, headers=headers)).status_code == 403


async def test_the_cash_register_requires_a_session(client: httpx.AsyncClient):
    assert (await client.get(CURRENT_SHIFT_URL)).status_code == 401
    assert (await open_shift(client, {}, 1, "100")).status_code == 401


async def test_a_shift_of_one_hotel_is_invisible_to_the_other(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    headers_a = bearer_header(two_hotels.a.manager.token)
    headers_b = bearer_header(two_hotels.b.manager.token)
    assert (await open_shift(client, headers_a, two_hotels.a.location_id, "100")).status_code == 201

    assert (await client.get(CURRENT_SHIFT_URL, headers=headers_b)).json() is None
    assert (await open_shift(client, headers_b, two_hotels.b.location_id, "50")).status_code == 201
    mine_b = (await client.get(CURRENT_SHIFT_URL, headers=headers_b)).json()
    assert mine_b["location_id"] == two_hotels.b.location_id
    assert two_hotels.a.location_name not in str(mine_b)
