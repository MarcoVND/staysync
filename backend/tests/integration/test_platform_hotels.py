"""Hotels section of the StaySync panel: list, detail and edit (HU-39)."""

from sqlalchemy import text

from backend.domain.users import UserRole
from backend.infrastructure.database.platform_hotels import SqlAlchemyHotelManagerDirectory
from tests.integration.conftest import bearer, login
from tests.integration.platform_helpers import API, add_member, fetch_all, sign_in

ADMIN = "admin@staysync.mx"
FORBIDDEN_KEYS = {"reservations", "guests", "payments", "password_hash"}


async def _set_status(session_factory, hotel_id: int, status: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = CAST(:status AS hotel_status) WHERE id = :id"),
            {"status": status, "id": hotel_id},
        )


async def _support(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory)
    return await sign_in(client, clock)


async def _super_admin(client, session_factory, clock) -> dict[str, str]:
    await add_member(session_factory, email=ADMIN, role="super_admin", mfa=True)
    return await sign_in(client, clock, ADMIN)


async def test_lists_every_hotel_and_finds_them_by_name_identifier_or_status(
    client, session_factory, clock, create_hotel
):
    gorrion = await create_hotel("Hotel Real del Gorrión", "real-del-gorrion")
    await create_hotel("Posada Azul", "posada-azul")
    suspended = await create_hotel("Casa Brisa", "casa-brisa")
    await _set_status(session_factory, suspended, "suspended")
    headers = await _support(client, session_factory, clock)

    everything = (await client.get(f"{API}/hoteles", headers=headers)).json()
    assert [hotel["name"] for hotel in everything["items"]] == [
        "Casa Brisa",
        "Hotel Real del Gorrión",
        "Posada Azul",
    ]
    assert everything["total"] == 3
    first = everything["items"][1]
    assert first["id"] == gorrion
    assert first["slug"] == "real-del-gorrion"
    assert first["status"] == "active"
    assert {"contact_email", "contact_phone", "created_at"} <= first.keys()

    async def names(**params: str) -> list[str]:
        response = await client.get(f"{API}/hoteles", headers=headers, params=params)
        assert response.status_code == 200
        return [hotel["name"] for hotel in response.json()["items"]]

    assert await names(search="gorrion") == ["Hotel Real del Gorrión"]  # accents do not matter
    assert await names(search="POSADA-az") == ["Posada Azul"]  # part of the identifier
    assert await names(status="suspended") == ["Casa Brisa"]
    assert await names(search="hotel", status="suspended") == []
    assert await names(search="100%") == []  # a typed wildcard is just a character

    page = (await client.get(f"{API}/hoteles", headers=headers, params={"page_size": 2})).json()
    assert (len(page["items"]), page["total"]) == (2, 3)


async def test_only_the_team_of_the_panel_can_see_the_hotels(client, create_user):
    await create_user()
    hotel_headers = bearer(await login(client))
    assert (await client.get(f"{API}/hoteles")).status_code == 401
    assert (await client.get(f"{API}/hoteles", headers=hotel_headers)).status_code == 401


async def test_the_detail_shows_the_managers_and_the_platform_log_of_that_hotel(
    client, session_factory, clock, hotel_id, create_hotel, create_user
):
    other = await create_hotel("Otro Hotel", "otro-hotel")
    await create_user("ana@hotel.mx", full_name="Ana López")
    await create_user("beto@hotel.mx", password=None, full_name="Beto Ruiz", is_active=False)
    await create_user("rita@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rita Recepción")
    await create_user("otro@hotel.mx", full_name="Gerente Ajeno", hotel=other)
    headers = await _super_admin(client, session_factory, clock)
    patched = await client.patch(
        f"{API}/hoteles/{hotel_id}", headers=headers, json={"contact_phone": "55 1234 5678"}
    )
    assert patched.status_code == 200
    await client.patch(f"{API}/hoteles/{other}", headers=headers, json={"name": "Otro Hotel Dos"})

    response = await client.get(f"{API}/hoteles/{hotel_id}", headers=headers)
    assert response.status_code == 200
    detail = response.json()
    assert not FORBIDDEN_KEYS & detail.keys()
    assert [manager["full_name"] for manager in detail["managers"]] == ["Ana López", "Beto Ruiz"]
    ana, beto = detail["managers"]
    assert (ana["email"], ana["is_active"], ana["has_password"]) == ("ana@hotel.mx", True, True)
    assert (beto["is_active"], beto["has_password"], beto["last_login_at"]) == (False, False, None)
    assert all(not FORBIDDEN_KEYS & manager.keys() for manager in detail["managers"])
    (entry,) = detail["history"]
    assert entry["action"] == "hotel_updated"
    assert entry["actor_name"] == "Sofía Ruiz"
    assert entry["new_values"] == {"contact_phone": "55 1234 5678"}

    assert (await client.get(f"{API}/hoteles/999999", headers=headers)).status_code == 404


async def test_reading_the_managers_leaves_no_hotel_in_the_transaction(
    platform_session_factory, hotel_id, create_user
):
    await create_user()
    async with platform_session_factory() as session, session.begin():
        managers = await SqlAlchemyHotelManagerDirectory(session).managers_of(hotel_id)
        visible_users = (await session.execute(text("SELECT count(*) FROM users"))).scalar_one()
    assert len(managers) == 1
    assert visible_users == 0


async def test_a_super_admin_edits_the_name_and_contact_but_never_the_identifier(
    client, session_factory, clock, hotel_id
):
    headers = await _super_admin(client, session_factory, clock)
    response = await client.patch(
        f"{API}/hoteles/{hotel_id}",
        headers=headers,
        json={
            "name": "  Hotel Renovado  ",
            "contact_email": "Contacto@Hotel.MX",
            "contact_phone": "+52 (55) 1234-5678",
            "slug": "otro-identificador",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["name"] == "Hotel Renovado"
    assert body["contact_email"] == "contacto@hotel.mx"
    assert body["slug"] != "otro-identificador"
    (row,) = await fetch_all(session_factory, "SELECT name, slug FROM hotels")
    assert (row.name, row.slug) == ("Hotel Renovado", body["slug"])

    cleared = await client.patch(
        f"{API}/hoteles/{hotel_id}", headers=headers, json={"contact_phone": None}
    )
    assert cleared.json()["contact_phone"] is None
    unchanged = await client.patch(
        f"{API}/hoteles/{hotel_id}", headers=headers, json={"name": "Hotel Renovado"}
    )
    assert unchanged.status_code == 200

    entries = await fetch_all(
        session_factory,
        "SELECT action, hotel_id, entity_type, old_values, new_values FROM platform_audit_logs "
        "WHERE action = 'hotel_updated' ORDER BY id",
    )
    assert len(entries) == 2  # the edit that changed nothing writes nothing
    assert entries[0].hotel_id == hotel_id
    assert entries[0].entity_type == "hotel"
    assert set(entries[0].new_values) == {"name", "contact_email", "contact_phone"}
    assert entries[1].old_values == {"contact_phone": "+52 (55) 1234-5678"}
    assert entries[1].new_values == {"contact_phone": None}


async def test_the_edit_rejects_wrong_values_next_to_their_field(
    client, session_factory, clock, hotel_id
):
    headers = await _super_admin(client, session_factory, clock)
    cases = [
        ({"name": "   "}, "name"),
        ({"name": None}, "name"),
        ({"name": "x" * 121}, "name"),
        ({"contact_email": "no-es-correo"}, "contact_email"),
        ({"contact_phone": "12-34"}, "contact_phone"),
        ({"contact_phone": "llámame"}, "contact_phone"),
    ]
    for body, field in cases:
        response = await client.patch(f"{API}/hoteles/{hotel_id}", headers=headers, json=body)
        assert response.status_code == 422, body
        assert list(response.json()["details"]) == [field], body
    assert (
        await fetch_all(
            session_factory, "SELECT 1 FROM platform_audit_logs WHERE action = 'hotel_updated'"
        )
        == []
    )
    assert (
        await client.patch(f"{API}/hoteles/999999", headers=headers, json={"name": "Nuevo"})
    ).status_code == 404


async def test_support_sees_the_hotels_but_cannot_edit_them(
    client, session_factory, clock, hotel_id
):
    headers = await _support(client, session_factory, clock)
    assert (await client.get(f"{API}/hoteles/{hotel_id}", headers=headers)).status_code == 200
    response = await client.patch(
        f"{API}/hoteles/{hotel_id}", headers=headers, json={"name": "Nuevo"}
    )
    assert response.status_code == 403
