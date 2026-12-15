"""HU-02: password recovery by email and activation of a new account, with the real database."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from backend.infrastructure.security import Sha256TokenHasher
from tests.integration.conftest import (
    PASSWORD,
    REFRESH_COOKIE,
    CreateHotel,
    CreateUser,
    bearer,
    login,
)
from tests.unit.fakes import FakeClock

SessionFactory = async_sessionmaker[AsyncSession]
FORGOT_URL = "/api/auth/password/forgot"
RESET_URL = "/api/auth/password/reset"
NEW_PASSWORD = "NuevaClave2026"
SAME_MESSAGE = "Si el correo está registrado, te enviamos un enlace para restablecer tu contraseña."
EXPIRED_MESSAGE = "El enlace venció o ya se usó"


def token_url(token: str) -> str:
    return f"/api/auth/password/token/{token}"


async def rows(session_factory: SessionFactory, query: str) -> list:
    async with session_factory() as session:
        return list((await session.execute(text(query))).mappings())


async def forgot(client: httpx.AsyncClient, email: str = "ana@hotel.mx") -> httpx.Response:
    return await client.post(FORGOT_URL, json={"email": email})


async def reset(
    client: httpx.AsyncClient, token: str, password: str = NEW_PASSWORD
) -> httpx.Response:
    return await client.post(RESET_URL, json={"token": token, "password": password})


async def emails_of_type(session_factory: SessionFactory, email_type: str) -> list:
    return await rows(
        session_factory,
        f"SELECT * FROM email_notifications WHERE type = '{email_type}' ORDER BY id",
    )


async def request_reset_token(
    client: httpx.AsyncClient, session_factory: SessionFactory, email: str = "ana@hotel.mx"
) -> str:
    assert (await forgot(client, email)).status_code == 202
    latest = (await emails_of_type(session_factory, "password_reset"))[-1]
    return parse_qs(urlparse(latest["template_data"]["reset_link"]).query)["token"][0]


async def set_hotel_status(session_factory: SessionFactory, status: str) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = CAST(:status AS hotel_status)"), {"status": status}
        )


# --- forgot ---


async def test_forgot_for_an_existing_user_answers_202_and_queues_the_reset_email(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    user_id = await create_user()

    response = await forgot(client)

    assert response.status_code == 202
    assert response.json() == {"message": SAME_MESSAGE}
    [email] = await emails_of_type(session_factory, "password_reset")
    assert email["recipient_email"] == "ana@hotel.mx"
    assert email["user_id"] == user_id
    data = email["template_data"]
    assert data["full_name"] == "Ana López"
    assert data["expires_in_minutes"] == 60
    assert data["reset_link"].startswith("https://app.staysync.test/restablecer?token=")


async def test_the_reset_token_is_stored_hashed_and_expires_in_one_hour(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    await create_user()

    raw_token = await request_reset_token(client, session_factory)

    [token] = await rows(session_factory, "SELECT * FROM auth_tokens")
    assert token["purpose"] == "password_reset"
    assert token["token_hash"] == Sha256TokenHasher().hash(raw_token)
    assert token["expires_at"] == clock.now() + timedelta(hours=1)
    assert token["used_at"] is None


async def test_forgot_answers_the_same_for_unknown_disabled_and_suspended_hotel_emails(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_hotel: CreateHotel,
    session_factory: SessionFactory,
):
    await create_user(email="activo@hotel.mx")
    await create_user(email="inactivo@hotel.mx", is_active=False)
    other_hotel = await create_hotel("Otro hotel", "otro-hotel")
    await create_user(email="suspendido@otro.mx", hotel=other_hotel)
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = 'suspended' WHERE id = :id"), {"id": other_hotel}
        )

    answers = [
        await forgot(client, email)
        for email in (
            "activo@hotel.mx",
            "nadie@hotel.mx",
            "inactivo@hotel.mx",
            "suspendido@otro.mx",
        )
    ]

    assert {(r.status_code, r.text) for r in answers} == {(202, answers[0].text)}
    assert len(await rows(session_factory, "SELECT * FROM auth_tokens")) == 1
    assert len(await emails_of_type(session_factory, "password_reset")) == 1


@pytest.mark.parametrize("status", ["suspended", "cancelled"])
async def test_forgot_creates_nothing_when_the_hotel_is_not_available(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    status: str,
):
    await create_user()
    await set_hotel_status(session_factory, status)

    response = await forgot(client)

    assert response.status_code == 202
    assert response.json() == {"message": SAME_MESSAGE}
    assert await rows(session_factory, "SELECT * FROM auth_tokens") == []
    assert await emails_of_type(session_factory, "password_reset") == []


async def test_forgot_works_for_a_hotel_in_trial(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    await set_hotel_status(session_factory, "trial")

    await forgot(client)

    assert len(await emails_of_type(session_factory, "password_reset")) == 1


async def test_forgot_finds_the_email_in_any_case(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()

    await forgot(client, "  ANA@Hotel.MX ")

    assert len(await emails_of_type(session_factory, "password_reset")) == 1


async def test_a_new_request_invalidates_the_previous_unused_link(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    first = await request_reset_token(client, session_factory)
    second = await request_reset_token(client, session_factory)

    assert (await client.get(token_url(first))).status_code == 410
    assert (await client.get(token_url(second))).status_code == 200


async def test_a_pending_user_can_recover_the_password_and_that_activates_the_account(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user(password=None)
    token = await request_reset_token(client, session_factory)

    assert (await reset(client, token)).status_code == 204

    await login(client, password=NEW_PASSWORD)


async def test_forgot_requests_are_limited_per_email_and_ip_without_revealing_the_account(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()

    known = [await forgot(client, "ana@hotel.mx") for _ in range(6)]
    unknown = [await forgot(client, "nadie@hotel.mx") for _ in range(6)]

    assert [r.status_code for r in known] == [202] * 5 + [429]
    assert [r.status_code for r in unknown] == [202] * 5 + [429]
    assert known[-1].json()["code"] == "too_many_attempts"
    assert len(await emails_of_type(session_factory, "password_reset")) == 5
    # Asking to recover does not block the real login of the account.
    await login(client)


async def test_forgot_does_not_accept_a_body_without_email(client: httpx.AsyncClient):
    response = await client.post(FORGOT_URL, json={})

    assert response.status_code == 422


# --- token ---


async def test_opening_a_reset_link_returns_the_hotel_and_the_user(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await request_reset_token(client, session_factory)

    response = await client.get(token_url(token))

    assert response.status_code == 200
    assert response.json() == {
        "purpose": "password_reset",
        "hotel_name": "Hotel Test",
        "user_full_name": "Ana López",
        "email": "ana@hotel.mx",
    }
    assert response.headers["cache-control"] == "no-store"


async def test_an_unknown_token_is_404_token_invalid(client: httpx.AsyncClient):
    response = await client.get(token_url("no-existe"))

    assert response.status_code == 404
    assert response.json()["code"] == "token_invalid"


async def test_an_expired_link_is_410(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    await create_user()
    token = await request_reset_token(client, session_factory)
    clock.advance(timedelta(hours=1))

    response = await client.get(token_url(token))

    assert response.status_code == 410
    assert response.json()["code"] == "token_expired"
    assert response.json()["message"] == EXPIRED_MESSAGE
    assert (await reset(client, token)).status_code == 410


async def test_the_reset_link_still_works_just_before_it_expires(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    await create_user()
    token = await request_reset_token(client, session_factory)
    clock.advance(timedelta(minutes=59))

    assert (await client.get(token_url(token))).status_code == 200


async def test_a_deactivated_user_or_unavailable_hotel_makes_the_link_410_without_revealing_it(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await request_reset_token(client, session_factory)

    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE users SET is_active = false"))
    assert (await client.get(token_url(token))).status_code == 410
    assert (await reset(client, token)).status_code == 410

    async with session_factory() as session, session.begin():
        await session.execute(text("UPDATE users SET is_active = true"))
    await set_hotel_status(session_factory, "suspended")
    assert (await client.get(token_url(token))).status_code == 410
    assert (await reset(client, token)).status_code == 410
    assert (await rows(session_factory, "SELECT used_at FROM auth_tokens"))[0]["used_at"] is None


# --- reset ---


async def test_reset_changes_the_password_and_the_link_is_single_use(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    await create_user()
    token = await request_reset_token(client, session_factory)

    response = await reset(client, token)

    assert response.status_code == 204
    assert response.content == b""
    [stored] = await rows(session_factory, "SELECT used_at FROM auth_tokens")
    assert stored["used_at"] == clock.now()
    old_password = await client.post(
        "/api/auth/login", json={"email": "ana@hotel.mx", "password": PASSWORD}
    )
    assert old_password.status_code == 401
    await login(client, password=NEW_PASSWORD)
    assert (await client.get(token_url(token))).status_code == 410
    again = await reset(client, token, "OtraClave20260")
    assert again.status_code == 410
    assert again.json()["code"] == "token_expired"


async def test_reset_requires_at_least_10_characters_and_keeps_the_link_usable(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await request_reset_token(client, session_factory)

    response = await reset(client, token, "corta123")

    assert response.status_code == 422
    assert response.json()["details"] == {
        "password": ["La contraseña debe tener al menos 10 caracteres"]
    }
    assert (await rows(session_factory, "SELECT used_at FROM auth_tokens"))[0]["used_at"] is None
    assert (await reset(client, token, "1234567890")).status_code == 204


async def test_reset_of_an_unknown_token_is_404(client: httpx.AsyncClient):
    response = await reset(client, "no-existe")

    assert response.status_code == 404
    assert response.json()["code"] == "token_invalid"


async def test_reset_closes_every_open_session_of_the_user_and_only_theirs(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    await create_user(email="otra@hotel.mx", full_name="Otra Persona")
    access = await login(client)
    other_access = await login(client, "otra@hotel.mx")
    client.cookies.clear()
    token = await request_reset_token(client, session_factory)

    await reset(client, token)

    assert (await client.get("/api/auth/me", headers=bearer(access))).status_code == 401
    assert (await client.get("/api/auth/me", headers=bearer(other_access))).status_code == 200
    sessions = await rows(
        session_factory,
        "SELECT u.email, s.revoked_at FROM user_sessions s JOIN users u ON u.id = s.user_id",
    )
    assert {row["email"]: row["revoked_at"] is not None for row in sessions} == {
        "ana@hotel.mx": True,
        "otra@hotel.mx": False,
    }
    assert REFRESH_COOKIE not in client.cookies


async def test_reset_queues_the_password_changed_email_in_the_hotel_time_zone(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    user_id = await create_user()
    token = await request_reset_token(client, session_factory)

    await reset(client, token)

    [email] = await emails_of_type(session_factory, "password_changed")
    assert email["recipient_email"] == "ana@hotel.mx"
    assert email["user_id"] == user_id
    assert email["template_data"] == {
        "full_name": "Ana López",
        "changed_at": "1 de enero de 2026, 02:00",
    }
    assert email["status"] == "queued"


async def test_reset_invalidates_the_other_unused_links_of_the_user(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    session_factory: SessionFactory,
    clock: FakeClock,
):
    user_id = await create_user()
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "INSERT INTO auth_tokens (hotel_id, user_id, purpose, token_hash, expires_at) "
                "SELECT hotel_id, id, 'account_setup', :token_hash, :expires_at "
                "FROM users WHERE id = :user_id"
            ),
            {
                "token_hash": Sha256TokenHasher().hash("enlace-de-alta"),
                "expires_at": clock.now() + timedelta(hours=72),
                "user_id": user_id,
            },
        )
    assert (await client.get(token_url("enlace-de-alta"))).status_code == 200
    token = await request_reset_token(client, session_factory)

    await reset(client, token)

    stored = await rows(session_factory, "SELECT used_at FROM auth_tokens")
    assert len(stored) == 2
    assert all(row["used_at"] is not None for row in stored)
    assert (await client.get(token_url("enlace-de-alta"))).status_code == 410


async def test_reset_is_audited_without_the_token_or_the_password(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    user_id = await create_user()
    token = await request_reset_token(client, session_factory)

    await reset(client, token)

    [entry] = await rows(session_factory, "SELECT * FROM audit_logs")
    assert entry["action"] == "password_reset"
    assert entry["entity_type"] == "user"
    assert entry["entity_id"] == user_id
    assert entry["user_id"] == user_id
    assert entry["ip_address"] is not None
    assert token not in str(dict(entry))
    assert NEW_PASSWORD not in str(dict(entry))


async def test_a_failed_reset_leaves_nothing_behind(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
):
    await create_user()
    token = await request_reset_token(client, session_factory)

    await reset(client, token, "corta")

    assert await emails_of_type(session_factory, "password_changed") == []
    assert await rows(session_factory, "SELECT * FROM audit_logs") == []


# --- activation (account_setup tokens issued by HU-03) ---


async def invite_user(client: httpx.AsyncClient, session_factory: SessionFactory) -> str:
    """The manager creates luis@hotel.mx through the API; returns the raw setup token of the email."""
    manager = bearer(await login(client, "gerente@hotel.mx"))
    created = await client.post(
        "/api/usuarios",
        json={"full_name": "Luis Pérez", "email": "luis@hotel.mx", "role": "receptionist"},
        headers=manager,
    )
    assert created.status_code == 201, created.text
    client.cookies.clear()
    [email] = await emails_of_type(session_factory, "account_setup")
    return parse_qs(urlparse(email["template_data"]["setup_link"]).query)["token"][0]


@pytest.fixture
async def setup_token(
    client: httpx.AsyncClient, create_user: CreateUser, session_factory: SessionFactory
) -> str:
    await create_user(email="gerente@hotel.mx", role=UserRole.MANAGER, full_name="Gerente Uno")
    return await invite_user(client, session_factory)


async def test_an_account_setup_token_describes_the_activation_and_lasts_72_hours(
    client: httpx.AsyncClient, setup_token: str, clock: FakeClock
):
    response = await client.get(token_url(setup_token))

    assert response.json() == {
        "purpose": "account_setup",
        "hotel_name": "Hotel Test",
        "user_full_name": "Luis Pérez",
        "email": "luis@hotel.mx",
    }
    clock.advance(timedelta(hours=71))
    assert (await client.get(token_url(setup_token))).status_code == 200
    clock.advance(timedelta(hours=1))
    assert (await client.get(token_url(setup_token))).status_code == 410


async def test_an_account_setup_token_activates_a_pending_user_who_can_then_log_in(
    client: httpx.AsyncClient, setup_token: str, session_factory: SessionFactory
):
    before = await client.post(
        "/api/auth/login", json={"email": "luis@hotel.mx", "password": NEW_PASSWORD}
    )
    assert before.status_code == 401

    assert (await reset(client, setup_token)).status_code == 204

    await login(client, "luis@hotel.mx", NEW_PASSWORD)
    [entry] = await rows(
        session_factory, "SELECT * FROM audit_logs WHERE action = 'account_activated'"
    )
    assert entry["entity_type"] == "user"
    assert len(await emails_of_type(session_factory, "password_changed")) == 1
    assert (await reset(client, setup_token)).status_code == 410


async def test_a_resent_invitation_leaves_only_the_newest_link_working(
    client: httpx.AsyncClient, setup_token: str, session_factory: SessionFactory
):
    manager = bearer(await login(client, "gerente@hotel.mx"))
    [user] = await rows(session_factory, "SELECT id FROM users WHERE email = 'luis@hotel.mx'")
    resent = await client.post(f"/api/usuarios/{user['id']}/reenviar-invitacion", headers=manager)
    assert resent.status_code == 202

    assert (await client.get(token_url(setup_token))).status_code == 410


# --- tenancy ---


async def test_a_link_only_changes_the_password_of_its_own_user_and_hotel(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_hotel: CreateHotel,
    session_factory: SessionFactory,
):
    other_hotel = await create_hotel("Hotel Dos", "hotel-dos")
    await create_user(email="ana@hotel.mx")
    await create_user(email="ana@dos.mx", hotel=other_hotel, full_name="Ana Dos")
    token = await request_reset_token(client, session_factory, "ana@dos.mx")

    summary = await client.get(token_url(token))
    await reset(client, token)

    assert summary.json()["hotel_name"] == "Hotel Dos"
    assert summary.json()["email"] == "ana@dos.mx"
    await login(client, "ana@dos.mx", NEW_PASSWORD)
    await login(client, "ana@hotel.mx", PASSWORD)  # the other hotel's Ana is untouched
    [email] = await emails_of_type(session_factory, "password_changed")
    assert email["hotel_id"] == other_hotel
    [entry] = await rows(session_factory, "SELECT hotel_id FROM audit_logs")
    assert entry["hotel_id"] == other_hotel
