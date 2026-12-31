"""The StaySync team resends a manager's setup link or invites another manager (HU-41)."""

from sqlalchemy import text

from backend.domain.users import UserRole
from tests.integration.platform_helpers import API, add_member, fetch_all, sign_in

ADMIN = "admin@staysync.mx"


async def _super_admin(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory, email=ADMIN, role="super_admin", mfa=True)
    return await sign_in(client, clock, ADMIN)


async def _support(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory)
    return await sign_in(client, clock)


async def _set_status(session_factory, hotel_id: int, status: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = CAST(:s AS hotel_status) WHERE id = :id"),
            {"s": status, "id": hotel_id},
        )


async def test_support_resends_the_link_and_the_previous_one_stops_working(
    client, session_factory, clock, hotel_id, create_user
):
    pending = await create_user("nuevo@hotel.mx", password=None)
    headers = await _support(client, session_factory, clock)
    url = f"{API}/hoteles/{hotel_id}/gerentes/{pending}/reenviar-invitacion"

    assert (await client.post(url, headers=headers)).status_code == 200
    response = await client.post(url, headers=headers)
    assert response.status_code == 200, response.text
    assert [entry["action"] for entry in response.json()["history"]][:2] == [
        "manager_invitation_resent",
        "manager_invitation_resent",
    ]

    tokens = await fetch_all(
        session_factory,
        f"SELECT used_at FROM auth_tokens WHERE user_id = {pending} ORDER BY id",
    )
    assert [token.used_at is None for token in tokens] == [False, True]
    emails = await fetch_all(
        session_factory,
        "SELECT type FROM email_notifications WHERE recipient_email = 'nuevo@hotel.mx'",
    )
    assert [email.type for email in emails] == ["account_setup", "account_setup"]
    hotel_entries = await fetch_all(
        session_factory,
        f"SELECT action, user_id, platform_user_id FROM audit_logs WHERE entity_id = {pending} "
        "AND action = 'invitation_resent'",
    )
    assert len(hotel_entries) == 2
    assert all(e.user_id is None and e.platform_user_id is not None for e in hotel_entries)


async def test_only_a_pending_manager_of_that_hotel_gets_a_new_link(
    client, session_factory, clock, hotel_id, create_user, create_hotel
):
    active = await create_user("activo@hotel.mx")
    receptionist = await create_user(
        "recepcion@hotel.mx", password=None, role=UserRole.RECEPTIONIST
    )
    other_hotel = await create_hotel("Otro", "otro-hotel")
    headers = await _support(client, session_factory, clock)

    def url(hotel: int, user: int) -> str:
        return f"{API}/hoteles/{hotel}/gerentes/{user}/reenviar-invitacion"

    already = await client.post(url(hotel_id, active), headers=headers)
    assert (already.status_code, already.json()["code"]) == (409, "user_already_active")
    assert (await client.post(url(hotel_id, receptionist), headers=headers)).status_code == 404
    assert (await client.post(url(other_hotel, active), headers=headers)).status_code == 404
    assert (await client.post(url(999999, active), headers=headers)).status_code == 404


async def test_a_super_admin_invites_another_manager(client, session_factory, clock, hotel_id):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(
        f"{API}/hoteles/{hotel_id}/gerentes",
        headers=headers,
        json={"full_name": " Lucía Pérez ", "email": "Lucia@Hotel.mx"},
    )
    assert response.status_code == 201, response.text
    (manager,) = response.json()["managers"]
    assert (manager["full_name"], manager["email"], manager["has_password"]) == (
        "Lucía Pérez",
        "lucia@hotel.mx",
        False,
    )
    assert response.json()["history"][0]["action"] == "manager_invited"
    (user,) = await fetch_all(
        session_factory, f"SELECT role, password_hash FROM users WHERE hotel_id = {hotel_id}"
    )
    assert (user.role, user.password_hash) == ("manager", None)
    (entry,) = await fetch_all(
        session_factory,
        f"SELECT action, platform_user_id FROM audit_logs WHERE hotel_id = {hotel_id}",
    )
    assert entry.action == "user_created" and entry.platform_user_id is not None


async def test_inviting_applies_the_email_rules(
    client, session_factory, clock, hotel_id, create_user
):
    await create_user("ocupado@hotel.mx")
    headers = await _super_admin(client, session_factory, clock)
    url = f"{API}/hoteles/{hotel_id}/gerentes"

    taken = await client.post(
        url, headers=headers, json={"full_name": "X", "email": "OCUPADO@hotel.mx"}
    )
    assert (taken.status_code, taken.json()["code"]) == (409, "email_unavailable")
    assert list(taken.json()["details"]) == ["email"]
    wrong = await client.post(url, headers=headers, json={"full_name": "X", "email": "no-es"})
    assert (wrong.status_code, list(wrong.json()["details"])) == (422, ["email"])
    empty = await client.post(url, headers=headers, json={"full_name": " ", "email": "a@b.mx"})
    assert (empty.status_code, list(empty.json()["details"])) == (422, ["full_name"])


async def test_support_cannot_invite_and_a_cancelled_hotel_gets_no_managers(
    client, session_factory, clock, hotel_id
):
    support = await _support(client, session_factory, clock)
    body = {"full_name": "Lucía", "email": "lucia@hotel.mx"}
    url = f"{API}/hoteles/{hotel_id}/gerentes"
    assert (await client.post(url, headers=support, json=body)).status_code == 403

    await _set_status(session_factory, hotel_id, "cancelled")
    admin = await _super_admin(client, session_factory, clock)
    response = await client.post(url, headers=admin, json=body)
    assert (response.status_code, response.json()["code"]) == (409, "hotel_cancelled")
    assert await fetch_all(session_factory, "SELECT 1 FROM users") == []
