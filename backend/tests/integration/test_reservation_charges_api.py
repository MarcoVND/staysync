"""HU-19: GET and POST /api/reservaciones/{id}/cargos."""

from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header

RESERVATIONS_URL = "/api/reservaciones"
EXTRA_CHARGES_URL = "/api/cargos-extra"
Factory = async_sessionmaker[AsyncSession]
# 3 nights of 800 in a double room: the lodging is 2400.
LODGING_TOTAL = Decimal("2400.00")


def charges_url(reservation_id: int) -> str:
    return f"{RESERVATIONS_URL}/{reservation_id}/cargos"


async def rows(session_factory: Factory, sql: str) -> list[tuple]:
    async with session_factory() as session:
        return [tuple(row) for row in (await session.execute(text(sql))).all()]


async def set_status(session_factory: Factory, reservation_id: int, status: str) -> None:
    cancellation = ", cancellation_type = 'guest_request'" if status == "cancelled" else ""
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                f"UPDATE reservations SET status = '{status}'{cancellation} WHERE id = {reservation_id}"
            )
        )


@pytest.fixture
async def in_house_id(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    session_factory: Factory,
) -> int:
    response = await create_reservation(client, manager_headers, rooms.first)
    assert response.status_code == 201, response.text
    reservation_id = int(response.json()["id"])
    await set_status(session_factory, reservation_id, "in_house")
    return reservation_id


async def catalog_charge(client: httpx.AsyncClient, headers: dict[str, str], name: str) -> dict:
    listed = (await client.get(EXTRA_CHARGES_URL, headers=headers)).json()
    return next(charge for charge in listed if charge["name"] == name)


async def set_suggested_amount(
    client: httpx.AsyncClient, headers: dict[str, str], name: str, amount: str
) -> dict:
    charge = await catalog_charge(client, headers, name)
    response = await client.patch(
        f"{EXTRA_CHARGES_URL}/{charge['id']}",
        json={"name": name, "suggested_amount": amount, "is_active": True},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def account_of(
    client: httpx.AsyncClient, headers: dict[str, str], reservation_id: int
) -> dict:
    return (await client.get(f"{RESERVATIONS_URL}/{reservation_id}", headers=headers)).json()


# --- Criterion: a catalog charge or a free one, with the amount adjustable ---


async def test_a_catalog_charge_defaults_to_the_suggested_amount(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    pet = await set_suggested_amount(client, manager_headers, "Mascota", "200")

    response = await client.post(
        charges_url(in_house_id),
        json={"extra_charge_type_id": pet["id"], "quantity": 2},
        headers=manager_headers,
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["description"] == "Mascota"
    assert (body["quantity"], Decimal(body["unit_amount"]), Decimal(body["subtotal"])) == (
        2,
        Decimal(200),
        Decimal(400),
    )
    assert body["room_code"] is None
    assert body["created_by_name"]


async def test_the_suggested_amount_can_be_adjusted(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    pet = await set_suggested_amount(client, manager_headers, "Mascota", "200")

    response = await client.post(
        charges_url(in_house_id),
        json={"extra_charge_type_id": pet["id"], "quantity": 1, "unit_amount": "150.50"},
        headers=manager_headers,
    )

    assert response.status_code == 201, response.text
    assert Decimal(response.json()["unit_amount"]) == Decimal("150.50")


async def test_a_free_charge_needs_description_and_amount(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    free = await client.post(
        charges_url(in_house_id),
        json={"description": "  Lavandería  ", "quantity": 3, "unit_amount": "40"},
        headers=manager_headers,
    )
    no_description = await client.post(
        charges_url(in_house_id),
        json={"quantity": 1, "unit_amount": "40"},
        headers=manager_headers,
    )
    no_amount = await client.post(
        charges_url(in_house_id),
        json={"description": "Lavandería", "quantity": 1},
        headers=manager_headers,
    )

    assert free.status_code == 201, free.text
    assert free.json()["description"] == "Lavandería"
    assert free.json()["extra_charge_type_id"] is None
    assert no_description.status_code == 422
    assert "description" in str(no_description.json())
    assert "Captura la descripción" in no_description.text
    assert no_amount.status_code == 422
    assert "unit_amount" in str(no_amount.json())


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"quantity": 0}, "quantity"),
        ({"quantity": -1}, "quantity"),
        ({"unit_amount": "-1"}, "unit_amount"),
        ({"unit_amount": "10.123"}, "unit_amount"),
    ],
)
async def test_quantity_and_amount_rules_are_422_next_to_the_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    in_house_id: int,
    changes: dict,
    field: str,
):
    body = {"description": "Extra", "quantity": 1, "unit_amount": "10"} | changes

    response = await client.post(charges_url(in_house_id), json=body, headers=manager_headers)

    assert response.status_code == 422
    assert field in str(response.json())


async def test_a_free_charge_of_zero_pesos_is_allowed(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    response = await client.post(
        charges_url(in_house_id),
        json={"description": "Cortesía", "quantity": 1, "unit_amount": "0"},
        headers=manager_headers,
    )

    assert response.status_code == 201


async def test_an_inactive_or_unknown_catalog_charge_is_refused(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    created = await client.post(
        EXTRA_CHARGES_URL,
        json={"name": "Desayuno", "suggested_amount": "80"},
        headers=manager_headers,
    )
    pet = created.json()
    closed = await client.patch(
        f"{EXTRA_CHARGES_URL}/{pet['id']}",
        json={"name": "Desayuno", "suggested_amount": "80", "is_active": False},
        headers=manager_headers,
    )
    assert closed.status_code == 200, closed.text

    inactive = await client.post(
        charges_url(in_house_id),
        json={"extra_charge_type_id": pet["id"], "quantity": 1},
        headers=manager_headers,
    )
    unknown = await client.post(
        charges_url(in_house_id),
        json={"extra_charge_type_id": 999999, "quantity": 1},
        headers=manager_headers,
    )

    assert inactive.status_code == 422
    assert "extra_charge_type_id" in str(inactive.json())
    assert unknown.status_code == 404


# --- Criterion: the room is optional and only of the reservation itself ---


async def test_the_charge_can_belong_to_a_room_of_the_reservation(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    detail = await account_of(client, manager_headers, in_house_id)
    room = detail["rooms"][0]

    response = await client.post(
        charges_url(in_house_id),
        json={
            "description": "Minibar",
            "quantity": 1,
            "unit_amount": "90",
            "reservation_room_id": room["id"],
        },
        headers=manager_headers,
    )

    assert response.status_code == 201, response.text
    assert response.json()["reservation_room_id"] == room["id"]
    assert response.json()["room_code"] == room["room_code"]


async def test_a_room_of_another_reservation_is_refused(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    in_house_id: int,
):
    other = await create_reservation(client, manager_headers, rooms.second)
    other_room = (await account_of(client, manager_headers, int(other.json()["id"])))["rooms"][0]

    response = await client.post(
        charges_url(in_house_id),
        json={
            "description": "Minibar",
            "quantity": 1,
            "unit_amount": "90",
            "reservation_room_id": other_room["id"],
        },
        headers=manager_headers,
    )

    assert response.status_code == 422
    assert "reservation_room_id" in str(response.json())
    assert "La habitación no pertenece a la reservación" in response.text


# --- Criterion: only «En estancia» ---


@pytest.mark.parametrize(
    "status", ["pending_deposit", "confirmed", "completed", "cancelled", "no_show"]
)
async def test_charges_are_refused_unless_the_reservation_is_in_house(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    in_house_id: int,
    session_factory: Factory,
    status: str,
):
    await set_status(session_factory, in_house_id, status)

    response = await client.post(
        charges_url(in_house_id),
        json={"description": "Extra", "quantity": 1, "unit_amount": "10"},
        headers=manager_headers,
    )

    assert response.status_code == 409
    assert response.json()["code"] == "charge_not_allowed"
    assert "solo en estancia" in response.json()["message"]
    assert await rows(session_factory, "SELECT count(*) FROM reservation_charges") == [(0,)]


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    post = await client.post(
        charges_url(999999),
        json={"description": "Extra", "quantity": 1, "unit_amount": "10"},
        headers=manager_headers,
    )
    get = await client.get(charges_url(999999), headers=manager_headers)

    assert (post.status_code, get.status_code) == (404, 404)


# --- Criterion: the charge shows in the account, the log and the allowed actions ---


async def test_the_account_and_the_balance_reflect_the_charge(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    before = (await account_of(client, manager_headers, in_house_id))["account"]

    await client.post(
        charges_url(in_house_id),
        json={"description": "Lavandería", "quantity": 3, "unit_amount": "40"},
        headers=manager_headers,
    )

    after = (await account_of(client, manager_headers, in_house_id))["account"]
    assert Decimal(before["charges_total"]) == 0
    assert Decimal(after["charges_total"]) == 120
    assert Decimal(after["total"]) == LODGING_TOTAL + 120
    assert Decimal(after["balance_due"]) == Decimal(before["balance_due"]) + 120


async def test_the_list_returns_the_charges_with_who_and_when(
    client: httpx.AsyncClient, manager_headers: dict[str, str], in_house_id: int
):
    pet = await set_suggested_amount(client, manager_headers, "Mascota", "200")
    await client.post(
        charges_url(in_house_id),
        json={"extra_charge_type_id": pet["id"], "quantity": 1},
        headers=manager_headers,
    )
    await client.post(
        charges_url(in_house_id),
        json={"description": "Lavandería", "quantity": 3, "unit_amount": "40"},
        headers=manager_headers,
    )

    response = await client.get(charges_url(in_house_id), headers=manager_headers)

    assert response.status_code == 200
    listed = response.json()
    assert [charge["description"] for charge in listed] == ["Mascota", "Lavandería"]
    assert [Decimal(charge["subtotal"]) for charge in listed] == [Decimal(200), Decimal(120)]
    assert all(charge["created_at"] and charge["created_by_id"] for charge in listed)


async def test_the_list_works_in_any_status(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    in_house_id: int,
    session_factory: Factory,
):
    await client.post(
        charges_url(in_house_id),
        json={"description": "Extra", "quantity": 1, "unit_amount": "10"},
        headers=manager_headers,
    )
    await set_status(session_factory, in_house_id, "completed")

    response = await client.get(charges_url(in_house_id), headers=manager_headers)

    assert response.status_code == 200
    assert len(response.json()) == 1


async def test_the_charge_is_audited_and_the_event_published_data_is_saved(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    in_house_id: int,
    session_factory: Factory,
):
    response = await client.post(
        charges_url(in_house_id),
        json={"description": "Lavandería", "quantity": 3, "unit_amount": "40"},
        headers=manager_headers,
    )

    charge_id = response.json()["id"]
    audit = await rows(
        session_factory,
        "SELECT entity_type, entity_id, new_values->>'description', new_values->>'subtotal', "
        "user_id IS NOT NULL FROM audit_logs WHERE action = 'reservation_charge_added'",
    )
    assert audit == [("reservation_charge", charge_id, "Lavandería", "120.00", True)]


async def test_add_charge_is_an_allowed_action_only_in_house(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    in_house_id: int,
    session_factory: Factory,
):
    in_house = await account_of(client, manager_headers, in_house_id)
    await set_status(session_factory, in_house_id, "confirmed")
    confirmed = await account_of(client, manager_headers, in_house_id)

    assert "add_charge" in in_house["allowed_actions"]
    assert "add_charge" not in confirmed["allowed_actions"]


# --- Permissions and tenants ---


async def test_the_receptionist_adds_charges_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    in_house_id: int,
):
    location_id = await create_location("Sede del personal")
    headers = {}
    for role in (UserRole.RECEPTIONIST, UserRole.HOUSEKEEPING):
        await create_user(email=f"{role.value}@hotel.mx", role=role, location_id=location_id)
        headers[role] = bearer(await login(client, f"{role.value}@hotel.mx"))
    body = {"description": "Extra", "quantity": 1, "unit_amount": "10"}

    receptionist = await client.post(
        charges_url(in_house_id), json=body, headers=headers[UserRole.RECEPTIONIST]
    )
    cleaning_post = await client.post(
        charges_url(in_house_id), json=body, headers=headers[UserRole.HOUSEKEEPING]
    )
    cleaning_get = await client.get(
        charges_url(in_house_id), headers=headers[UserRole.HOUSEKEEPING]
    )

    assert receptionist.status_code == 201
    assert cleaning_post.status_code == 403
    assert cleaning_get.status_code == 403


async def test_another_hotel_cannot_read_nor_add_charges(
    client: httpx.AsyncClient,
    in_house_id: int,
    two_hotels: TwoHotels,
    session_factory: Factory,
    manager_headers: dict[str, str],
):
    await client.post(
        charges_url(in_house_id),
        json={"description": "Extra", "quantity": 1, "unit_amount": "10"},
        headers=manager_headers,
    )
    other = bearer_header(two_hotels.a.manager.token)

    get = await client.get(charges_url(in_house_id), headers=other)
    post = await client.post(
        charges_url(in_house_id),
        json={"description": "Intruso", "quantity": 1, "unit_amount": "10"},
        headers=other,
    )

    assert get.status_code == 404
    assert post.status_code == 404
    assert await rows(session_factory, "SELECT count(*) FROM reservation_charges") == [(1,)]
