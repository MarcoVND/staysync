import asyncio

import httpx
from sqlalchemy import text
from typer.testing import CliRunner

from backend.cli.create_manager import app as create_manager_app
from tests.integration.conftest import CreateUser

runner = CliRunner()


async def run_create_manager(password: str, *, name: str = "Ana López", email: str = "ana@hotel.mx"):
    # The command runs its own event loop, so it must not run in the test's loop thread.
    return await asyncio.to_thread(
        runner.invoke,
        create_manager_app,
        ["--name", name, "--email", email],
        env={"STAYSYNC_MANAGER_PASSWORD": password},
    )


async def count_users(session_factory) -> int:
    async with session_factory() as session:
        return (await session.execute(text("SELECT count(*) FROM users"))).scalar_one()


async def test_create_manager_creates_a_manager_who_can_log_in(
    client: httpx.AsyncClient, session_factory
):
    result = await run_create_manager("Secreta123", email="Ana@Hotel.mx")

    assert result.exit_code == 0, result.output
    assert "Gerente creado correctamente" in result.output
    response = await client.post("/auth/login", json={"email": "ana@hotel.mx", "password": "Secreta123"})
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"
    async with session_factory() as session:
        is_active = (await session.execute(text("SELECT is_active FROM users"))).scalar_one()
    assert is_active


async def test_create_manager_rejects_duplicate_email(
    engine, session_factory, create_user: CreateUser
):
    await create_user(email="ana@hotel.mx")

    result = await run_create_manager("Secreta123", email="ANA@hotel.mx")

    assert result.exit_code != 0
    assert "Ya existe un usuario con ese correo" in result.output
    assert await count_users(session_factory) == 1


async def test_create_manager_rejects_short_password(engine, session_factory):
    result = await run_create_manager("corta12")

    assert result.exit_code != 0
    assert "al menos 8 caracteres" in result.output
    assert await count_users(session_factory) == 0
