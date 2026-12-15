from datetime import timedelta

import httpx
import pytest
from sqlalchemy import text

from backend.domain.users import UserRole
from tests.integration.conftest import PASSWORD, CreateUser

INVALID_CREDENTIALS = {
    "code": "invalid_credentials",
    "message": "Correo o contraseña incorrectos",
    "details": None,
}


async def count_sessions(session_factory) -> int:
    async with session_factory() as session:
        return (await session.execute(text("SELECT count(*) FROM user_sessions"))).scalar_one()


async def test_login_with_valid_credentials(client: httpx.AsyncClient, create_user: CreateUser):
    user_id = await create_user()

    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"] == {
        "id": user_id,
        "full_name": "Ana López",
        "email": "ana@hotel.mx",
        "role": "manager",
        "location_id": None,
        "home_module": "dashboard",
        "modules": [
            "dashboard",
            "reservations",
            "front_desk",
            "cash_register",
            "housekeeping",
            "reports",
            "configuration",
            "users",
        ],
    }


async def test_login_ignores_email_case_and_spaces(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user(email="ana@hotel.mx")

    response = await client.post(
        "/api/auth/login", json={"email": " Ana@Hotel.MX ", "password": PASSWORD}
    )

    assert response.status_code == 200


async def test_login_records_last_login_and_session_metadata(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, clock
):
    user_id = await create_user()

    await client.post(
        "/api/auth/login",
        json={"email": "ana@hotel.mx", "password": PASSWORD},
        headers={"User-Agent": "pytest-agent"},
    )

    async with session_factory() as session:
        last_login = (
            await session.execute(
                text("SELECT last_login_at FROM users WHERE id = :id"), {"id": user_id}
            )
        ).scalar_one()
        row = (
            await session.execute(
                text("SELECT user_agent, ip_address, created_at, expires_at FROM user_sessions")
            )
        ).one()
    assert last_login == clock.now()
    assert row.user_agent == "pytest-agent"
    assert row.ip_address is not None
    assert row.expires_at - row.created_at == timedelta(hours=12)


@pytest.mark.parametrize(
    ("email", "password"),
    [("ana@hotel.mx", "incorrecta"), ("nadie@hotel.mx", PASSWORD), ("ana@hotel.mx", "")],
    ids=["wrong password", "unknown email", "empty password"],
)
async def test_invalid_credentials_return_the_same_generic_error(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory, email, password
):
    await create_user()

    response = await client.post("/api/auth/login", json={"email": email, "password": password})

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS
    assert await count_sessions(session_factory) == 0


async def test_inactive_user_cannot_log_in(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user(is_active=False)

    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS
    assert await count_sessions(session_factory) == 0


async def test_user_without_password_cannot_log_in(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user(password=None)

    response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS
    assert await count_sessions(session_factory) == 0


@pytest.mark.parametrize("payload", [{"email": "ana@hotel.mx"}, {"password": PASSWORD}, {}])
async def test_incomplete_login_data_is_a_validation_error(
    client: httpx.AsyncClient, session_factory, payload
):
    response = await client.post("/api/auth/login", json=payload)

    assert response.status_code == 422
    assert await count_sessions(session_factory) == 0


async def test_login_returns_role_data_for_receptionist(
    client: httpx.AsyncClient, create_user: CreateUser
):
    await create_user(email="rosa@hotel.mx", role=UserRole.RECEPTIONIST)

    response = await client.post(
        "/api/auth/login", json={"email": "rosa@hotel.mx", "password": PASSWORD}
    )

    user = response.json()["user"]
    assert user["home_module"] == "reservations"
    assert "reports" not in user["modules"]
