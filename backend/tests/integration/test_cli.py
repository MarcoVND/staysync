import asyncio

import httpx
from sqlalchemy import text
from typer.testing import CliRunner

from backend.cli.create_hotel import app as create_hotel_app
from backend.cli.create_manager import app as create_manager_app
from backend.cli.seed_dev import app as seed_dev_app
from tests.integration.conftest import TEST_HOTEL_SLUG, CreateUser

runner = CliRunner()


async def run_create_manager(
    password: str,
    *,
    name: str = "Ana López",
    email: str = "ana@hotel.mx",
    hotel: str = TEST_HOTEL_SLUG,
):
    # The command runs its own event loop, so it must not run in the test's loop thread.
    return await asyncio.to_thread(
        runner.invoke,
        create_manager_app,
        ["--hotel", hotel, "--name", name, "--email", email],
        env={"STAYSYNC_MANAGER_PASSWORD": password},
    )


async def count_users(session_factory) -> int:
    async with session_factory() as session:
        return (await session.execute(text("SELECT count(*) FROM users"))).scalar_one()


async def test_create_manager_creates_a_manager_who_can_log_in(
    client: httpx.AsyncClient, session_factory, hotel_id: int
):
    result = await run_create_manager("Secreta123", email="Ana@Hotel.mx")

    assert result.exit_code == 0, result.output
    assert "Gerente creado correctamente" in result.output
    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": "Secreta123"}
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"
    async with session_factory() as session:
        is_active = (await session.execute(text("SELECT is_active FROM users"))).scalar_one()
    assert is_active


async def test_create_manager_rejects_duplicate_email(
    engine, session_factory, create_user: CreateUser, hotel_id: int
):
    await create_user(email="ana@hotel.mx")

    result = await run_create_manager("Secreta123", email="ANA@hotel.mx")

    assert result.exit_code != 0
    assert "Ya existe un usuario con ese correo" in result.output
    assert await count_users(session_factory) == 1


async def test_create_manager_rejects_short_password(engine, session_factory, hotel_id):
    result = await run_create_manager("corta12")

    assert result.exit_code != 0
    assert "al menos 10 caracteres" in result.output
    assert await count_users(session_factory) == 0


async def test_create_manager_belongs_to_the_given_hotel(session_factory, create_hotel, hotel_id):
    other_hotel_id = await create_hotel("Otro Hotel", "otro-hotel")

    result = await run_create_manager("Secreta123", hotel="otro-hotel")

    assert result.exit_code == 0, result.output
    async with session_factory() as session:
        owner_hotel = (await session.execute(text("SELECT hotel_id FROM users"))).scalar_one()
    assert owner_hotel == other_hotel_id != hotel_id


async def test_create_manager_rejects_unknown_hotel(engine, session_factory):
    result = await run_create_manager("Secreta123", hotel="no-existe")

    assert result.exit_code != 0
    assert "No existe un hotel con el slug «no-existe»" in result.output
    assert await count_users(session_factory) == 0


async def test_create_manager_rejects_duplicate_email_in_another_hotel(
    session_factory, create_hotel, create_user: CreateUser, hotel_id
):
    await create_user(email="ana@hotel.mx")
    await create_hotel("Otro Hotel", "otro-hotel")

    result = await run_create_manager("Secreta123", hotel="otro-hotel", email="ANA@hotel.mx")

    assert result.exit_code != 0
    assert "Ya existe un usuario con ese correo" in result.output
    assert await count_users(session_factory) == 1


async def run_create_hotel(*args: str):
    return await asyncio.to_thread(runner.invoke, create_hotel_app, list(args))


async def test_create_hotel_provisions_settings_and_extra_charges(engine, session_factory):
    result = await run_create_hotel("--name", "Hotel Nuevo", "--slug", "hotel-nuevo")

    assert result.exit_code == 0, result.output
    assert "Hotel creado correctamente: hotel-nuevo" in result.output
    async with session_factory() as session:
        timezone = (await session.execute(text("SELECT timezone FROM hotel_settings"))).scalar_one()
        charges = (
            (await session.execute(text("SELECT system_code FROM extra_charge_types ORDER BY id")))
            .scalars()
            .all()
        )
    assert timezone == "America/Mexico_City"
    assert charges == ["additional_person", "late_checkout", "pet", "damages"]


async def test_create_hotel_rejects_invalid_and_duplicate_slugs(engine):
    invalid = await run_create_hotel("--name", "Hotel", "--slug", "Hotel Raro")
    assert invalid.exit_code != 0
    assert "El slug solo puede tener minúsculas" in invalid.output

    assert (await run_create_hotel("--name", "Hotel", "--slug", "uno")).exit_code == 0
    duplicate = await run_create_hotel("--name", "Otro", "--slug", "uno")
    assert duplicate.exit_code != 0
    assert "Ya existe un hotel con ese slug" in duplicate.output


async def test_seed_dev_requires_confirmation_and_is_idempotent(engine, session_factory):
    refused = await asyncio.to_thread(runner.invoke, seed_dev_app, [])
    assert refused.exit_code != 0
    assert "--yes" in refused.output

    for _ in range(2):
        result = await asyncio.to_thread(runner.invoke, seed_dev_app, ["--yes"])
        assert result.exit_code == 0, result.output

    async with session_factory() as session:
        counts = {
            table: (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            for table in ("hotels", "locations", "users", "platform_users")
        }
        housekeeping_locations = (
            (
                await session.execute(
                    text("SELECT location_id FROM users WHERE role = 'housekeeping'")
                )
            )
            .scalars()
            .all()
        )
    assert counts == {"hotels": 2, "locations": 3, "users": 6, "platform_users": 1}
    assert None not in housekeeping_locations
