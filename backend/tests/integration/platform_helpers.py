"""Accounts and logins of the StaySync panel for the tests."""

import json
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import httpx
import pyotp
from sqlalchemy import text

from backend.infrastructure.config import get_settings
from backend.infrastructure.security import FernetSecretCipher, PwdlibPasswordHasher
from tests.unit.fakes import FakeClock

API = "/api/plataforma"
PLATFORM_PASSWORD = "Plataforma-2026"
PLATFORM_COOKIE = "staysync_platform_refresh"
SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


async def add_member(
    session_factory,
    email: str = "sofia@staysync.mx",
    role: str = "support",
    password: str | None = PLATFORM_PASSWORD,
    mfa: bool = False,
    is_active: bool = True,
) -> int:
    cipher = FernetSecretCipher(get_settings().require_totp_encryption_keys())
    async with session_factory() as session, session.begin():
        return (
            await session.execute(
                text(
                    "INSERT INTO platform_users (full_name, email, password_hash, role, mfa_enabled, "
                    "totp_secret, is_active) VALUES ('Sofía Ruiz', :email, :password, "
                    "CAST(:role AS platform_role), :mfa, :secret, :is_active) RETURNING id"
                ),
                {
                    "email": email,
                    "password": PwdlibPasswordHasher().hash(password) if password else None,
                    "role": role,
                    "mfa": mfa,
                    "secret": cipher.encrypt(SECRET) if mfa else None,
                    "is_active": is_active,
                },
            )
        ).scalar_one()


def code_for(clock: FakeClock, secret: str = SECRET) -> str:
    return pyotp.TOTP(secret).at(clock.now())


def wrong_code(clock: FakeClock, secret: str = SECRET) -> str:
    valid = {
        pyotp.TOTP(secret).at(clock.now() + timedelta(seconds=30 * offset)) for offset in (-1, 0, 1)
    }
    return next(code for code in ("000000", "111111", "222222", "333333") if code not in valid)


async def platform_login(
    client: httpx.AsyncClient,
    email: str = "sofia@staysync.mx",
    password: str = PLATFORM_PASSWORD,
) -> httpx.Response:
    return await client.post(f"{API}/auth/login", json={"email": email, "password": password})


async def sign_in(
    client: httpx.AsyncClient, clock: FakeClock, email: str = "sofia@staysync.mx"
) -> dict[str, str]:
    """Bearer headers of a member, with the second factor if it is on."""
    response = await platform_login(client, email)
    assert response.status_code == 200, response.text
    body = response.json()
    if body["status"] == "mfa_required":
        response = await client.post(
            f"{API}/auth/mfa", json={"mfa_token": body["mfa_token"], "code": code_for(clock)}
        )
        assert response.status_code == 200, response.text
        body = response.json()
    assert body["status"] == "authenticated"
    return {"Authorization": f"Bearer {body['access_token']}"}


async def fetch_all(session_factory, sql: str) -> Sequence[Any]:
    async with session_factory() as session:
        return (await session.execute(text(sql))).all()


async def audit_actions(session_factory) -> list[str]:
    rows = await fetch_all(session_factory, "SELECT action FROM platform_audit_logs ORDER BY id")
    return [row.action for row in rows]


async def audit_dump(session_factory) -> str:
    rows = await fetch_all(
        session_factory, "SELECT old_values, new_values FROM platform_audit_logs"
    )
    return json.dumps([[row.old_values, row.new_values] for row in rows])
