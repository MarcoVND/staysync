"""Shared setup of the HU-13 integration tests: a hotel with two double rooms and a way to book them."""

import httpx

RESERVATIONS_URL = "/api/reservaciones"
QUOTE_URL = "/api/reservaciones/cotizar"
GUESTS_URL = "/api/huespedes"
# The fake clock is 2026-01-01: these three nights are in the future. 800 per night, 2 included, 4 maximum.
STAY = {"check_in": "2026-03-10", "check_out": "2026-03-13"}
NEW_GUEST = {
    "full_name": "José Muñoz",
    "phone": "55 1234 5678",
    "email": "jose@correo.mx",
    "origin": "Puebla",
}


def reservation_body(*room_ids: int, guests: int = 2, **changes: object) -> dict[str, object]:
    body: dict[str, object] = {
        **STAY,
        "rooms": [{"room_id": room_id, "guests": guests} for room_id in room_ids],
        "source": "phone",
        "guest": NEW_GUEST,
    }
    return body | changes


async def create_reservation(
    client: httpx.AsyncClient, headers: dict[str, str], *room_ids: int, **changes: object
) -> httpx.Response:
    return await client.post(
        RESERVATIONS_URL, json=reservation_body(*room_ids, **changes), headers=headers
    )
