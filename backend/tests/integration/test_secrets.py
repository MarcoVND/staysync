import hashlib

import httpx
from sqlalchemy import text

from tests.integration.conftest import (
    PASSWORD,
    CreateUser,
    bearer,
    login_with_refresh_token,
)


async def test_database_stores_hashes_not_plain_secrets(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user()
    access_token, refresh_token = await login_with_refresh_token(client)

    async with session_factory() as session:
        password_hash = (
            await session.execute(text("SELECT password_hash FROM users"))
        ).scalar_one()
        token_hash = (
            await session.execute(text("SELECT refresh_token_hash FROM user_sessions"))
        ).scalar_one()

    assert password_hash != PASSWORD
    assert password_hash.startswith("$argon2")
    assert token_hash != refresh_token
    assert token_hash == hashlib.sha256(refresh_token.encode()).hexdigest()
    assert access_token not in token_hash


async def test_responses_never_expose_the_password_or_its_hash(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory
):
    await create_user()
    login_response = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )
    token = login_response.json()["access_token"]
    me_response = await client.get("/api/auth/me", headers=bearer(token))
    async with session_factory() as session:
        password_hash = (
            await session.execute(text("SELECT password_hash FROM users"))
        ).scalar_one()

    for response in (login_response, me_response):
        assert PASSWORD not in response.text
        assert password_hash not in response.text
        assert "password" not in response.json().get("user", response.json())
