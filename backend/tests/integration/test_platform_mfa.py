"""Second factor of the StaySync team (HU-36)."""

import asyncio
from datetime import timedelta

import pytest

from tests.integration.conftest import bearer
from tests.integration.platform_helpers import (
    API,
    PLATFORM_COOKIE,
    PLATFORM_PASSWORD,
    SECRET,
    add_member,
    audit_actions,
    audit_dump,
    code_for,
    fetch_all,
    platform_login,
    sign_in,
    wrong_code,
)

ADMIN = "admin@staysync.mx"


async def _setup_token(client) -> dict[str, str]:
    body = (await platform_login(client)).json()
    assert body["status"] == "mfa_setup_required"
    assert body["expires_in"] == 900
    return bearer(body["setup_token"])


async def test_a_super_admin_must_set_it_up_before_continuing(client, session_factory, clock):
    await add_member(session_factory, role="super_admin")
    headers = await _setup_token(client)
    assert (await client.get(f"{API}/auth/me", headers=headers)).status_code == 401

    setup = (await client.post(f"{API}/mfa/configurar", headers=headers)).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    assert setup["secret"] in setup["otpauth_uri"]

    wrong = await client.post(
        f"{API}/mfa/activar", headers=headers, json={"code": wrong_code(clock, setup["secret"])}
    )
    assert wrong.status_code == 422
    (user,) = await fetch_all(session_factory, "SELECT mfa_enabled FROM platform_users")
    assert user.mfa_enabled is False

    activated = await client.post(
        f"{API}/mfa/activar", headers=headers, json={"code": code_for(clock, setup["secret"])}
    )
    assert activated.status_code == 200
    session = activated.json()["session"]
    assert session["user"]["mfa_enabled"] is True
    assert PLATFORM_COOKIE in activated.cookies
    me = await client.get(f"{API}/auth/me", headers=bearer(session["access_token"]))
    assert me.status_code == 200
    assert await audit_actions(session_factory) == ["mfa_enabled", "login"]

    # The setup token is spent and the next login asks for the code.
    assert (await client.post(f"{API}/mfa/configurar", headers=headers)).status_code == 401
    assert (await platform_login(client)).json()["status"] == "mfa_required"


async def test_the_secret_is_stored_encrypted_and_never_logged(client, session_factory, clock):
    await add_member(session_factory, role="super_admin")
    headers = await _setup_token(client)
    secret = (await client.post(f"{API}/mfa/configurar", headers=headers)).json()["secret"]
    await client.post(f"{API}/mfa/activar", headers=headers, json={"code": code_for(clock, secret)})

    (user,) = await fetch_all(session_factory, "SELECT totp_secret FROM platform_users")
    assert user.totp_secret and secret not in user.totp_secret
    assert secret not in await audit_dump(session_factory)


async def test_support_turns_it_on_and_off(client, session_factory, clock):
    await add_member(session_factory)
    headers = await sign_in(client, clock)
    secret = (await client.post(f"{API}/mfa/configurar", headers=headers)).json()["secret"]

    activated = await client.post(
        f"{API}/mfa/activar", headers=headers, json={"code": code_for(clock, secret)}
    )
    assert activated.json() == {"session": None}
    assert (await client.post(f"{API}/mfa/configurar", headers=headers)).status_code == 409

    clock.advance(timedelta(seconds=30))
    code = code_for(clock, secret)
    bad_password = await client.post(
        f"{API}/mfa/desactivar", headers=headers, json={"password": "no-es-esta", "code": code}
    )
    assert bad_password.status_code == 422
    assert list(bad_password.json()["details"]) == ["password"]
    bad_code = await client.post(
        f"{API}/mfa/desactivar",
        headers=headers,
        json={"password": PLATFORM_PASSWORD, "code": wrong_code(clock, secret)},
    )
    assert list(bad_code.json()["details"]) == ["code"]

    done = await client.post(
        f"{API}/mfa/desactivar",
        headers=headers,
        json={"password": PLATFORM_PASSWORD, "code": code},
    )
    assert done.status_code == 204
    (user,) = await fetch_all(
        session_factory, "SELECT mfa_enabled, totp_secret FROM platform_users"
    )
    assert tuple(user) == (False, None)
    assert await audit_actions(session_factory) == ["login", "mfa_enabled", "mfa_disabled"]


async def test_a_super_admin_cannot_turn_it_off(client, session_factory, clock):
    await add_member(session_factory, role="super_admin", mfa=True)
    headers = await sign_in(client, clock)
    clock.advance(timedelta(seconds=30))

    response = await client.post(
        f"{API}/mfa/desactivar",
        headers=headers,
        json={"password": PLATFORM_PASSWORD, "code": code_for(clock)},
    )

    assert response.status_code == 409
    assert response.json()["code"] == "mfa_required"


async def test_a_replaced_setup_cannot_be_activated(client, session_factory, clock):
    await add_member(session_factory)
    headers = await sign_in(client, clock)
    first = (await client.post(f"{API}/mfa/configurar", headers=headers)).json()["secret"]
    await client.post(f"{API}/mfa/configurar", headers=headers)

    response = await client.post(
        f"{API}/mfa/activar", headers=headers, json={"code": code_for(clock, first)}
    )

    assert response.status_code == 422


async def test_a_super_admin_resets_the_factor_of_another_member(client, session_factory, clock):
    admin_id = await add_member(session_factory, ADMIN, role="super_admin", mfa=True)
    member_id = await add_member(session_factory, mfa=True)
    member_headers = await sign_in(client, clock)
    admin_headers = await sign_in(client, clock, ADMIN)

    response = await client.post(f"{API}/equipo/{member_id}/restablecer-mfa", headers=admin_headers)

    assert response.status_code == 204
    assert (await client.get(f"{API}/auth/me", headers=member_headers)).status_code == 401
    assert (await platform_login(client)).json()["status"] == "authenticated"
    (entry,) = await fetch_all(
        session_factory,
        "SELECT platform_user_id, entity_id FROM platform_audit_logs WHERE action = 'mfa_reset'",
    )
    assert tuple(entry) == (admin_id, member_id)


async def test_who_can_reset_a_factor(client, session_factory, clock):
    admin_id = await add_member(session_factory, ADMIN, role="super_admin", mfa=True)
    await add_member(session_factory)
    support = await sign_in(client, clock)
    admin = await sign_in(client, clock, ADMIN)

    def reset(member_id: int, headers):
        return client.post(f"{API}/equipo/{member_id}/restablecer-mfa", headers=headers)

    assert (await reset(admin_id, support)).status_code == 403
    assert (await reset(admin_id, admin)).json()["code"] == "cannot_reset_own_mfa"
    assert (await reset(9999, admin)).status_code == 404
    assert (await reset(admin_id, {})).status_code == 401


@pytest.mark.parametrize("requests", [12])
async def test_simultaneous_guesses_never_exceed_the_limit(
    client, session_factory, clock, requests
):
    await add_member(session_factory, mfa=True)
    token = (await platform_login(client)).json()["mfa_token"]
    body = {"mfa_token": token, "code": wrong_code(clock, SECRET)}

    responses = await asyncio.gather(
        *(client.post(f"{API}/auth/mfa", json=body) for _ in range(requests))
    )

    statuses = [response.status_code for response in responses]
    assert set(statuses) <= {422, 429}
    assert statuses.count(422) <= 5
