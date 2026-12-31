"""A super admin creates a client hotel and invites its first manager (HU-38)."""

import pytest

from tests.integration.platform_helpers import API, add_member, fetch_all, sign_in

ADMIN = "admin@staysync.mx"


def _body(**overrides: object) -> dict[str, object]:
    return {
        "name": "Hotel Sol de Pátzcuaro",
        "slug": "sol-patzcuaro",
        "timezone": "America/Mexico_City",
        "status": "trial",
        "contact_email": "Contacto@SolPatzcuaro.mx",
        "contact_phone": "434 342 1000",
        "manager_full_name": "Elena Ríos",
        "manager_email": "Elena@SolPatzcuaro.mx",
        **overrides,
    }


async def _super_admin(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory, email=ADMIN, role="super_admin", mfa=True)
    return await sign_in(client, clock, ADMIN)


async def _counts(session_factory) -> tuple[int, int, int, int]:
    (row,) = await fetch_all(
        session_factory,
        "SELECT (SELECT count(*) FROM hotels) AS hotels, (SELECT count(*) FROM users) AS users, "
        "(SELECT count(*) FROM auth_tokens) AS tokens, "
        "(SELECT count(*) FROM email_notifications) AS emails",
    )
    return row.hotels, row.users, row.tokens, row.emails


async def test_creates_the_hotel_with_its_defaults_and_invites_the_manager(
    client, session_factory, clock
):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(f"{API}/hoteles", headers=headers, json=_body())
    assert response.status_code == 201, response.text
    detail = response.json()
    hotel_id = detail["id"]
    assert (detail["name"], detail["slug"], detail["status"]) == (
        "Hotel Sol de Pátzcuaro",
        "sol-patzcuaro",
        "trial",
    )
    assert detail["contact_email"] == "contacto@solpatzcuaro.mx"
    (manager,) = detail["managers"]
    assert (manager["email"], manager["has_password"], manager["is_active"]) == (
        "elena@solpatzcuaro.mx",
        False,
        True,
    )
    assert [entry["action"] for entry in detail["history"]] == ["manager_invited", "hotel_created"]

    (settings,) = await fetch_all(
        session_factory,
        f"SELECT deposit_percentage, hold_hours, reschedule_validity_value, "
        f"reschedule_validity_unit, check_in_time::text, check_out_time::text, timezone "
        f"FROM hotel_settings WHERE hotel_id = {hotel_id}",
    )
    assert (float(settings.deposit_percentage), settings.hold_hours) == (50.0, 24)
    assert (settings.reschedule_validity_value, settings.reschedule_validity_unit) == (3, "month")
    assert (settings.check_in_time, settings.check_out_time) == ("15:00:00", "12:00:00")
    assert settings.timezone == "America/Mexico_City"
    charges = await fetch_all(
        session_factory,
        f"SELECT system_code FROM extra_charge_types WHERE hotel_id = {hotel_id} ORDER BY id",
    )
    assert [charge.system_code for charge in charges] == [
        "additional_person",
        "late_checkout",
        "pet",
        "damages",
    ]

    (user,) = await fetch_all(
        session_factory,
        f"SELECT id, role, password_hash FROM users WHERE hotel_id = {hotel_id}",
    )
    assert (user.role, user.password_hash) == ("manager", None)
    (token,) = await fetch_all(
        session_factory, f"SELECT purpose, used_at FROM auth_tokens WHERE user_id = {user.id}"
    )
    assert (token.purpose, token.used_at) == ("account_setup", None)
    (email,) = await fetch_all(
        session_factory,
        f"SELECT type, recipient_email FROM email_notifications WHERE hotel_id = {hotel_id}",
    )
    assert (email.type, email.recipient_email) == ("account_setup", "elena@solpatzcuaro.mx")
    (hotel_entry,) = await fetch_all(
        session_factory,
        f"SELECT action, user_id, platform_user_id FROM audit_logs WHERE hotel_id = {hotel_id}",
    )
    assert (hotel_entry.action, hotel_entry.user_id) == ("user_created", None)
    assert hotel_entry.platform_user_id is not None


async def test_a_taken_identifier_or_email_creates_nothing_and_says_which(
    client, session_factory, clock, create_hotel, create_user
):
    await create_hotel("Hotel Existente", "hotel-existente")
    await create_user("ocupado@hotel.mx")
    headers = await _super_admin(client, session_factory, clock)
    before = await _counts(session_factory)

    taken_slug = await client.post(
        f"{API}/hoteles", headers=headers, json=_body(slug="hotel-existente")
    )
    assert taken_slug.status_code == 409
    assert taken_slug.json()["code"] == "slug_unavailable"
    assert list(taken_slug.json()["details"]) == ["slug"]

    taken_email = await client.post(
        f"{API}/hoteles", headers=headers, json=_body(manager_email="OCUPADO@hotel.mx")
    )
    assert taken_email.status_code == 409
    assert taken_email.json()["code"] == "email_unavailable"
    assert list(taken_email.json()["details"]) == ["manager_email"]

    assert await _counts(session_factory) == before
    assert (
        await fetch_all(
            session_factory, "SELECT 1 FROM platform_audit_logs WHERE action LIKE 'hotel_%'"
        )
        == []
    )


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"name": "  "}, "name"),
        ({"slug": "Hotel Sol"}, "slug"),
        ({"slug": "sol--patzcuaro"}, "slug"),
        ({"timezone": "Marte/Olympus"}, "timezone"),
        ({"status": "suspended"}, "status"),
        ({"contact_email": "no-es-correo"}, "contact_email"),
        ({"manager_full_name": " "}, "manager_full_name"),
        ({"manager_email": "elena"}, "manager_email"),
    ],
)
async def test_rejects_each_wrong_field(client, session_factory, clock, overrides, field):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.post(f"{API}/hoteles", headers=headers, json=_body(**overrides))
    assert response.status_code == 422, response.text
    assert list(response.json()["details"]) == [field]
    assert await fetch_all(session_factory, "SELECT 1 FROM hotels") == []


async def test_only_a_super_admin_creates_hotels(client, session_factory, clock):
    await add_member(session_factory)
    headers = await sign_in(client, clock)
    response = await client.post(f"{API}/hoteles", headers=headers, json=_body())
    assert response.status_code == 403
    assert await fetch_all(session_factory, "SELECT 1 FROM hotels") == []
