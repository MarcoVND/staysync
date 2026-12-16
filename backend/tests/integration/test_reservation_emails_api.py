"""HU-29: confirmation email in the payment transaction and the «Correos enviados» tab (GET /api/reservaciones/{id}/correos)."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from backend.infrastructure.database.payment_repository import SqlAlchemyPaymentRepository
from tests.integration.conftest import CreateLocation, CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import NEW_GUEST, create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_payments_api import SHIFTS_URL, cash, pay, scalar, shift  # noqa: F401


def emails_url(reservation_id: int) -> str:
    return f"/api/reservaciones/{reservation_id}/correos"


@pytest.fixture
async def reservation_id(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
) -> int:
    response = await create_reservation(client, manager_headers, rooms.first)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def test_a_new_reservation_has_no_emails(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int
):
    response = await client.get(emails_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200
    assert response.json() == []


async def test_the_confirmation_and_the_receipt_appear_in_the_tab_newest_first(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,  # noqa: F811
):
    payment_id = (await pay(client, manager_headers, reservation_id, cash("1200"))).json()[
        "payment_id"
    ]
    await client.post(f"/api/comprobantes/{payment_id}/enviar", headers=manager_headers)

    response = await client.get(emails_url(reservation_id), headers=manager_headers)

    assert response.status_code == 200
    emails = response.json()
    assert [(email["type"], email["recipient_email"], email["status"]) for email in emails] == [
        ("payment_receipt", NEW_GUEST["email"], "queued"),
        ("reservation_confirmed", NEW_GUEST["email"], "queued"),
    ]
    assert emails[0]["id"] > emails[1]["id"]
    assert emails[1]["created_at"]
    assert emails[1]["sent_at"] is None
    assert set(emails[0]) == {"id", "type", "recipient_email", "status", "created_at", "sent_at"}


async def test_the_confirmation_is_a_snapshot_with_everything_the_guest_needs(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,  # noqa: F811
    session_factory: async_sessionmaker[AsyncSession],
):
    await pay(client, manager_headers, reservation_id, cash("1200"))

    data = await scalar(
        session_factory,
        "SELECT template_data::text FROM email_notifications WHERE type = 'reservation_confirmed'",
    )

    assert isinstance(data, str)
    for expected in (
        "R-",
        "José Muñoz",
        "10 de marzo de 2026",
        "13 de marzo de 2026",
        '"location_name": "Centro"',
        "$2,400.00",
        "$1,200.00",
        "15:00",
        "12:00",
    ):
        assert expected in data, expected


async def test_a_failure_after_the_confirmation_leaves_no_email_and_no_confirmation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,  # noqa: F811
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
):
    async def explode(self: SqlAlchemyPaymentRepository, payment_id: int) -> None:
        raise RuntimeError("the receipt cannot be read")

    monkeypatch.setattr(SqlAlchemyPaymentRepository, "get_receipt", explode)

    with pytest.raises(RuntimeError):
        await pay(client, manager_headers, reservation_id, cash("1200"))

    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0
    assert await scalar(session_factory, "SELECT status FROM reservations") == "pending_deposit"
    assert await scalar(session_factory, "SELECT count(*) FROM payments") == 0


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(emails_url(9999), headers=manager_headers)).status_code == 404


async def test_the_receptionist_can_read_the_tab_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    reservation_id: int,
):
    location = await create_location("Sucursal Sur")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)

    receptionist = await client.get(
        emails_url(reservation_id),
        headers=bearer(await login(client, "recepcion@hotel.mx")),
    )
    housekeeping = await client.get(
        emails_url(reservation_id),
        headers=bearer(await login(client, "limpieza@hotel.mx")),
    )

    assert receptionist.status_code == 200
    assert housekeeping.status_code == 403


async def test_the_tab_requires_a_session(client: httpx.AsyncClient):
    assert (await client.get(emails_url(1))).status_code == 401


async def test_another_hotel_cannot_read_the_emails_of_a_reservation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,  # noqa: F811
    two_hotels: TwoHotels,
):
    await pay(client, manager_headers, reservation_id, cash("1200"))

    other = await client.get(
        emails_url(reservation_id), headers=bearer_header(two_hotels.a.manager.token)
    )

    assert other.status_code == 404
    assert NEW_GUEST["email"] not in other.text
