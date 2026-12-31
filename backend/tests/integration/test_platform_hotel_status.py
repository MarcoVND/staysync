"""A super admin suspends, reactivates or cancels a hotel (HU-40)."""

import pytest

from tests.integration.conftest import TEST_HOTEL_SLUG, bearer, login
from tests.integration.platform_helpers import API, add_member, fetch_all, sign_in

ADMIN = "admin@staysync.mx"


async def _super_admin(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory, email=ADMIN, role="super_admin", mfa=True)
    return await sign_in(client, clock, ADMIN)


async def _history(session_factory, hotel_id: int):
    return await fetch_all(
        session_factory,
        "SELECT action, old_values, new_values FROM platform_audit_logs "
        f"WHERE hotel_id = {hotel_id} ORDER BY id",
    )


async def test_suspending_cuts_access_at_once_and_reactivating_gives_it_back(
    client, session_factory, clock, hotel_id, create_user
):
    await create_user()
    token = await login(client)
    headers = await _super_admin(client, session_factory, clock)

    suspended = await client.post(
        f"{API}/hoteles/{hotel_id}/suspender",
        headers=headers,
        json={"reason": "  Falta de pago de diciembre "},
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"
    me = await client.get("/api/auth/me", headers=bearer(token))
    assert (me.status_code, me.json()["code"]) == (403, "hotel_unavailable")

    reactivated = await client.post(f"{API}/hoteles/{hotel_id}/reactivar", headers=headers, json={})
    assert reactivated.status_code == 200, reactivated.text
    assert reactivated.json()["status"] == "active"
    assert (await client.get("/api/auth/me", headers=bearer(token))).status_code == 200
    assert (await fetch_all(session_factory, "SELECT count(*) AS n FROM users"))[0].n == 1

    history = await _history(session_factory, hotel_id)
    assert [entry.action for entry in history] == ["hotel_suspended", "hotel_reactivated"]
    assert (history[0].old_values, history[0].new_values) == (
        {"status": "active"},
        {"status": "suspended", "reason": "Falta de pago de diciembre"},
    )
    assert history[1].new_values == {"status": "active", "reason": None}
    assert [entry["action"] for entry in reactivated.json()["history"]][:2] == [
        "hotel_reactivated",
        "hotel_suspended",
    ]


async def test_cancelling_asks_for_the_identifier_and_is_final(
    client, session_factory, clock, hotel_id
):
    headers = await _super_admin(client, session_factory, clock)
    url = f"{API}/hoteles/{hotel_id}"

    wrong = await client.post(
        f"{url}/cancelar", headers=headers, json={"reason": "Baja", "confirmation": "otro"}
    )
    assert wrong.status_code == 422
    assert list(wrong.json()["details"]) == ["confirmation"]

    cancelled = await client.post(
        f"{url}/cancelar",
        headers=headers,
        json={"reason": "Cierre del hotel", "confirmation": TEST_HOTEL_SLUG},
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    # The data stays: the settings and extra charges of the hotel are still there.
    assert await fetch_all(
        session_factory, f"SELECT 1 FROM hotel_settings WHERE hotel_id = {hotel_id}"
    )

    for action, body in [
        ("reactivar", {}),
        ("suspender", {"reason": "x"}),
        ("cancelar", {"reason": "x", "confirmation": TEST_HOTEL_SLUG}),
    ]:
        response = await client.post(f"{url}/{action}", headers=headers, json=body)
        assert response.status_code == 409
        assert response.json()["code"] == "invalid_hotel_transition"
    assert [entry.action for entry in await _history(session_factory, hotel_id)] == [
        "hotel_cancelled"
    ]


async def test_an_operating_hotel_cannot_be_reactivated(client, session_factory, clock, hotel_id):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(f"{API}/hoteles/{hotel_id}/reactivar", headers=headers, json={})
    assert response.status_code == 409
    assert response.json()["message"] == "Solo se puede reactivar un hotel suspendido"


@pytest.mark.parametrize(
    ("action", "body"),
    [("suspender", {"reason": "  "}), ("cancelar", {"confirmation": TEST_HOTEL_SLUG})],
)
async def test_stopping_the_service_needs_a_reason(
    client, session_factory, clock, hotel_id, action, body
):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(f"{API}/hoteles/{hotel_id}/{action}", headers=headers, json=body)
    assert response.status_code == 422
    assert list(response.json()["details"]) == ["reason"]
    assert await _history(session_factory, hotel_id) == []


async def test_support_cannot_change_the_status(client, session_factory, clock, hotel_id):
    await add_member(session_factory)
    headers = await sign_in(client, clock)
    response = await client.post(
        f"{API}/hoteles/{hotel_id}/suspender", headers=headers, json={"reason": "Prueba"}
    )
    assert response.status_code == 403


async def test_an_unknown_hotel_is_a_404(client, session_factory, clock):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(
        f"{API}/hoteles/999999/suspender", headers=headers, json={"reason": "x"}
    )
    assert response.status_code == 404
