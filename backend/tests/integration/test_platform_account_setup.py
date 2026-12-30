"""`staysync-create-super-admin` and the link that defines the first password (HU-34)."""

import asyncio
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from typer.testing import CliRunner

from backend.cli.create_super_admin import app as create_super_admin_app
from backend.domain.enums import AuthTokenPurpose
from backend.domain.tokens import NewAuthToken
from backend.infrastructure.database.platform_auth_tokens import (
    SqlAlchemyPlatformAuthTokenRepository,
)
from backend.infrastructure.security import Sha256TokenHasher
from tests.integration.platform_helpers import (
    API,
    add_member,
    audit_actions,
    fetch_all,
    platform_login,
)

NEW_PASSWORD = "Nueva-clave-2026"


async def run_command(*args: str, email: str = "Admin@StaySync.mx"):
    return await asyncio.to_thread(
        CliRunner().invoke,
        create_super_admin_app,
        ["--name", "Marta Díaz", "--email", email, *args],
    )


def token_in(output: str) -> str:
    link = next(line for line in output.splitlines() if line.startswith("https://"))
    assert urlsplit(link).path == "/admin/activar-cuenta"
    return parse_qs(urlsplit(link).query)["token"][0]


async def test_the_first_super_admin_defines_the_password_and_must_set_up_the_factor(
    client, session_factory
):
    result = await run_command()
    assert result.exit_code == 0, result.output
    token = token_in(result.output)

    summary = await client.get(f"{API}/auth/password/token/{token}")
    assert summary.json() == {
        "purpose": "account_setup",
        "user_full_name": "Marta Díaz",
        "email": "admin@staysync.mx",
    }
    short = await client.post(
        f"{API}/auth/password/reset", json={"token": token, "password": "corta"}
    )
    assert short.status_code == 422
    done = await client.post(
        f"{API}/auth/password/reset", json={"token": token, "password": NEW_PASSWORD}
    )
    assert done.status_code == 204
    again = await client.post(
        f"{API}/auth/password/reset", json={"token": token, "password": NEW_PASSWORD}
    )
    assert again.status_code == 410

    login = await platform_login(client, "admin@staysync.mx", NEW_PASSWORD)
    assert login.json()["status"] == "mfa_setup_required"
    assert await audit_actions(session_factory) == ["platform_user_created", "account_activated"]
    (stored,) = await fetch_all(session_factory, "SELECT token_hash FROM platform_auth_tokens")
    assert stored.token_hash != token


async def test_it_fails_if_there_is_an_active_super_admin(engine, session_factory):
    await add_member(session_factory, "otro@staysync.mx", role="super_admin")

    refused = await run_command()
    assert refused.exit_code == 1
    assert "Ya existe un super admin activo" in refused.output

    assert (await run_command("--force")).exit_code == 0


async def test_an_inactive_super_admin_does_not_block_it(engine, session_factory):
    await add_member(session_factory, "otro@staysync.mx", role="super_admin", is_active=False)

    assert (await run_command()).exit_code == 0


async def test_force_gives_a_new_link_to_a_pending_account(client, session_factory):
    first = token_in((await run_command()).output)
    second = token_in((await run_command("--force")).output)

    assert (await client.get(f"{API}/auth/password/token/{first}")).status_code == 410
    assert (await client.get(f"{API}/auth/password/token/{second}")).status_code == 200


async def test_it_never_touches_an_account_already_in_use(engine, session_factory):
    await add_member(session_factory, "admin@staysync.mx", role="super_admin", mfa=True)

    result = await run_command("--force")

    assert result.exit_code == 1
    assert "Ya existe un miembro del equipo con ese correo" in result.output


async def test_an_invalid_email_is_refused(engine, session_factory):
    assert (await run_command(email="sin-arroba")).exit_code == 1


async def test_an_unknown_link_answers_404(client, engine):
    assert (await client.get(f"{API}/auth/password/token/inventado")).status_code == 404


@pytest.mark.parametrize("is_active", [True, False])
async def test_an_expired_link_or_a_deactivated_member_answer_410(
    client, session_factory, clock, is_active
):
    member_id = await add_member(session_factory, password=None, is_active=is_active)
    lifetime = timedelta(hours=1)
    async with session_factory() as session, session.begin():
        await SqlAlchemyPlatformAuthTokenRepository(session).add(
            NewAuthToken(
                member_id,
                AuthTokenPurpose.ACCOUNT_SETUP,
                Sha256TokenHasher().hash("enlace"),
                clock.now() + lifetime,
            )
        )
    if is_active:
        clock.advance(lifetime)

    assert (await client.get(f"{API}/auth/password/token/enlace")).status_code == 410
