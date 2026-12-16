"""HU-13: the guest catalog (/api/huespedes): search without accents, create, history, correct, isolation."""

import httpx
import pytest

from backend.domain.users import UserRole
from tests.integration.conftest import CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import (
    GUESTS_URL,
    NEW_GUEST,
    create_reservation,
)
from tests.integration.tenancy import TwoHotels, bearer_header


async def create_guest(
    client: httpx.AsyncClient, headers: dict[str, str], **changes: object
) -> dict[str, object]:
    response = await client.post(GUESTS_URL, json=NEW_GUEST | changes, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def names(client: httpx.AsyncClient, headers: dict[str, str], query: str | None) -> list[str]:
    response = await client.get(GUESTS_URL, params={"q": query} if query else {}, headers=headers)
    assert response.status_code == 200, response.text
    return [guest["full_name"] for guest in response.json()]


async def test_creating_a_guest_returns_it_with_its_optional_data(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    guest = await create_guest(client, manager_headers)

    assert guest["full_name"] == "José Muñoz"
    assert guest["email"] == "jose@correo.mx"
    assert guest["origin"] == "Puebla"
    assert guest["id"]


async def test_the_email_is_optional(client: httpx.AsyncClient, manager_headers: dict[str, str]):
    guest = await create_guest(client, manager_headers, email="  ", origin=None)

    assert guest["email"] is None
    assert guest["origin"] is None


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"full_name": "   "}, "full_name"),
        ({"phone": "123"}, "phone"),
        ({"email": "sin-arroba"}, "email"),
    ],
)
async def test_a_wrong_guest_is_a_422_next_to_its_field(
    client: httpx.AsyncClient, manager_headers: dict[str, str], changes: dict[str, str], field: str
):
    response = await client.post(GUESTS_URL, json=NEW_GUEST | changes, headers=manager_headers)

    assert response.status_code == 422
    assert field in response.json()["details"]


async def test_the_search_ignores_letter_case_and_accents(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create_guest(client, manager_headers)
    await create_guest(
        client, manager_headers, full_name="Lucía Pérez", phone="5559876543", email=None
    )

    for query in ("jose", "JOSÉ", "muñoz", "MUNOZ", "munoz jose", "  José   Muñoz "):
        assert await names(client, manager_headers, query) == ["José Muñoz"], query
    assert await names(client, manager_headers, "lucia perez") == ["Lucía Pérez"]
    assert await names(client, manager_headers, "perez") == ["Lucía Pérez"]


async def test_the_search_also_finds_by_phone_and_email_and_lists_by_name_without_a_query(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create_guest(client, manager_headers)
    await create_guest(
        client, manager_headers, full_name="Ana Ruiz", phone="5559876543", email=None
    )

    assert await names(client, manager_headers, "9876543") == ["Ana Ruiz"]
    assert await names(client, manager_headers, "JOSE@correo") == ["José Muñoz"]
    assert await names(client, manager_headers, None) == ["Ana Ruiz", "José Muñoz"]
    assert await names(client, manager_headers, "nadie") == []


async def test_wildcards_typed_in_the_search_are_just_characters(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    await create_guest(client, manager_headers)

    assert await names(client, manager_headers, "%") == []
    assert await names(client, manager_headers, "_o_e") == []


async def test_the_guest_detail_lists_the_history_of_reservations(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
):
    first = await create_reservation(client, manager_headers, rooms.first, rooms.second)
    guest_id = first.json()["guest"]["id"]
    await create_reservation(
        client,
        manager_headers,
        rooms.first,
        guest=None,
        guest_id=guest_id,
        check_in="2026-04-01",
        check_out="2026-04-03",
    )

    response = await client.get(f"{GUESTS_URL}/{guest_id}", headers=manager_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] == "José Muñoz"
    assert [(r["folio"], r["status"], r["room_codes"]) for r in body["reservations"]] == [
        ("R-000002", "pending_deposit", ["101"]),
        ("R-000001", "pending_deposit", ["101", "102"]),
    ]
    assert body["reservations"][1]["check_in"] == "2026-03-10"
    assert body["reservations"][1]["check_out"] == "2026-03-13"


async def test_correcting_a_guest_changes_only_what_was_sent(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    guest = await create_guest(client, manager_headers)

    response = await client.patch(
        f"{GUESTS_URL}/{guest['id']}",
        json={"phone": "5550001111", "email": None},
        headers=manager_headers,
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["phone"], body["email"], body["origin"]) == ("5550001111", None, "Puebla")
    assert body["full_name"] == "José Muñoz"


async def test_a_wrong_correction_is_a_422(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    guest = await create_guest(client, manager_headers)

    response = await client.patch(
        f"{GUESTS_URL}/{guest['id']}", json={"email": "mal"}, headers=manager_headers
    )

    assert response.status_code == 422
    assert "email" in response.json()["details"]


async def test_an_unknown_guest_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(f"{GUESTS_URL}/999", headers=manager_headers)).status_code == 404
    patch = await client.patch(
        f"{GUESTS_URL}/999", json={"phone": "5550001111"}, headers=manager_headers
    )
    assert patch.status_code == 404


async def test_the_receptionist_manages_guests_but_housekeeping_and_anonymous_cannot(
    client: httpx.AsyncClient, create_user: CreateUser, create_location
):
    location = await create_location()
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))

    assert (await client.post(GUESTS_URL, json=NEW_GUEST, headers=receptionist)).status_code == 201
    for headers in (housekeeping, {}):
        assert (await client.get(GUESTS_URL, headers=headers)).status_code in (401, 403)
        assert (await client.post(GUESTS_URL, json=NEW_GUEST, headers=headers)).status_code in (
            401,
            403,
        )
    assert (await client.get(GUESTS_URL, headers=housekeeping)).status_code == 403


async def test_each_hotel_sees_only_its_own_guests(
    client: httpx.AsyncClient, two_hotels: TwoHotels
):
    headers_a = bearer_header(two_hotels.a.manager.token)
    headers_b = bearer_header(two_hotels.b.manager.token)
    guest = await create_guest(client, headers_a)

    assert await names(client, headers_b, "jose") == []
    assert await names(client, headers_b, None) == []
    assert (await client.get(f"{GUESTS_URL}/{guest['id']}", headers=headers_b)).status_code == 404
    patch = await client.patch(
        f"{GUESTS_URL}/{guest['id']}", json={"phone": "5550001111"}, headers=headers_b
    )
    assert patch.status_code == 404
    assert await names(client, headers_a, "jose") == ["José Muñoz"]
