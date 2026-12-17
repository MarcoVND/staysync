"""HU-21: payments (POST /api/reservaciones/{id}/pagos) and receipts (/api/comprobantes)."""

import asyncio
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.users import UserRole
from tests.integration.conftest import CreateLocation, CreateUser, Rooms, bearer, login
from tests.integration.reservations_helpers import NEW_GUEST, create_reservation
from tests.integration.tenancy import TwoHotels, bearer_header

SHIFTS_URL = "/api/caja/turnos"
RECEIPTS_URL = "/api/comprobantes"
# One double room for three nights at 800: total 2400, deposit (50 %) 1200.
TOTAL = Decimal("2400.00")
DEPOSIT = Decimal("1200.00")


def payments_url(reservation_id: int) -> str:
    return f"/api/reservaciones/{reservation_id}/pagos"


def cash(amount: str, received: str | None = None) -> dict[str, object]:
    return {"method": "cash", "amount": amount, "amount_received": received or amount}


def transfer(amount: str, reference: str | None = "SPEI-123") -> dict[str, object]:
    return {"method": "transfer", "amount": amount, "reference": reference}


def body(*lines: dict[str, object], concept: str = "deposit") -> dict[str, object]:
    return {"concept": concept, "lines": list(lines)}


async def pay(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    reservation_id: int,
    *lines: dict[str, object],
    concept: str = "deposit",
) -> httpx.Response:
    return await client.post(
        payments_url(reservation_id), json=body(*lines, concept=concept), headers=headers
    )


@pytest.fixture
async def shift(
    client: httpx.AsyncClient, manager_headers: dict[str, str], create_location: CreateLocation
) -> int:
    location_id = await create_location("Sucursal Centro")
    response = await client.post(
        SHIFTS_URL,
        json={"location_id": location_id, "opening_float": "500"},
        headers=manager_headers,
    )
    assert response.status_code == 201
    return int(response.json()["id"])


@pytest.fixture
async def reservation_id(
    client: httpx.AsyncClient, manager_headers: dict[str, str], rooms: Rooms
) -> int:
    response = await create_reservation(client, manager_headers, rooms.first)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


async def row(session_factory: async_sessionmaker[AsyncSession], sql: str) -> tuple[object, ...]:
    async with session_factory() as session:
        return tuple((await session.execute(text(sql))).one())


async def scalar(session_factory: async_sessionmaker[AsyncSession], sql: str) -> object:
    return (await row(session_factory, sql))[0]


# --- Shift ---


async def test_without_an_open_shift_the_payment_is_a_409_no_open_shift(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await pay(client, manager_headers, reservation_id, cash("100"))

    assert response.status_code == 409
    assert response.json()["code"] == "no_open_shift"
    assert await scalar(session_factory, "SELECT count(*) FROM payments") == 0


# --- Registering ---


async def test_a_combined_payment_returns_the_receipt_with_every_datum(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await pay(
        client, manager_headers, reservation_id, cash("500", "600"), transfer("200")
    )

    assert response.status_code == 201, response.text
    receipt = response.json()
    assert receipt["receipt_number"] == "C-000001"
    assert receipt["hotel_name"] == "Hotel Test"
    assert receipt["location_name"] == "Sucursal Centro"
    assert receipt["cashier_name"] == "Gerente Uno"
    assert receipt["guest_name"] == NEW_GUEST["full_name"]
    assert receipt["folio"].startswith("R-")
    assert receipt["concept"] == "deposit"
    assert receipt["issued_at"].startswith("2026-01-01T08:00:00")
    assert receipt["printed_at"] is None
    assert [Decimal(line["amount"]) for line in receipt["lines"]] == [500, 200]
    assert Decimal(receipt["lines"][0]["amount_received"]) == 600
    assert Decimal(receipt["lines"][0]["change"]) == 100
    assert receipt["lines"][1]["reference"] == "SPEI-123"
    assert Decimal(receipt["total"]) == 700
    assert Decimal(receipt["change_total"]) == 100
    assert Decimal(receipt["remaining_balance"]) == TOTAL - 700
    assert receipt["reservation_confirmed"] is False
    assert await scalar(session_factory, "SELECT count(*) FROM payment_lines") == 2
    shift_of_payment = await scalar(session_factory, "SELECT cash_shift_id FROM payments")
    assert shift_of_payment == shift


async def test_a_payment_that_does_not_cover_the_deposit_does_not_confirm(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await pay(client, manager_headers, reservation_id, cash("1199.99"))

    status, confirmed_at, hold = await row(
        session_factory, "SELECT status, confirmed_at, hold_expires_at FROM reservations"
    )
    assert status == "pending_deposit"
    assert confirmed_at is None
    assert hold is not None
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_covering_the_deposit_with_several_payments_confirms_the_reservation(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    first = await pay(client, manager_headers, reservation_id, cash("700"))
    second = await pay(client, manager_headers, reservation_id, transfer("500"))

    assert first.json()["reservation_confirmed"] is False
    assert second.json()["reservation_confirmed"] is True
    status, confirmed_at, hold = await row(
        session_factory, "SELECT status, confirmed_at, hold_expires_at FROM reservations"
    )
    assert status == "confirmed"
    assert confirmed_at.isoformat().startswith("2026-01-01T08:00:00")  # type: ignore[attr-defined]
    assert hold is None
    history = await row(
        session_factory,
        "SELECT from_status, to_status FROM reservation_status_history "
        "WHERE to_status = 'confirmed'",
    )
    assert history == ("pending_deposit", "confirmed")
    email = await row(
        session_factory,
        "SELECT type, recipient_email, status, reservation_id FROM email_notifications",
    )
    assert email[:3] == ("reservation_confirmed", NEW_GUEST["email"], "queued")
    actions = await scalar(
        session_factory,
        "SELECT string_agg(action, ',' ORDER BY id) FROM audit_logs "
        "WHERE action IN ('payment_registered', 'reservation_confirmed')",
    )
    assert actions == "payment_registered,payment_registered,reservation_confirmed"


async def test_a_confirmed_reservation_stays_confirmed_and_sends_nothing_more(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    await pay(client, manager_headers, reservation_id, cash("1200"))
    response = await pay(client, manager_headers, reservation_id, cash("100"), concept="balance")

    assert response.status_code == 201
    assert response.json()["reservation_confirmed"] is False
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 1


async def test_a_guest_without_email_confirms_without_queueing_an_email(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    guest = {k: v for k, v in NEW_GUEST.items() if k != "email"}
    created = await create_reservation(client, manager_headers, rooms.first, guest=guest)
    reservation = created.json()["id"]

    response = await pay(client, manager_headers, reservation, cash("1200"))

    assert response.json()["reservation_confirmed"] is True
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


async def test_receipt_numbers_are_consecutive(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    numbers = [
        (await pay(client, manager_headers, reservation_id, cash("100"))).json()["receipt_number"]
        for _ in range(3)
    ]

    assert numbers == ["C-000001", "C-000002", "C-000003"]


async def test_a_failed_payment_does_not_burn_a_receipt_number(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    assert (await pay(client, manager_headers, reservation_id, cash("9999"))).status_code == 422

    response = await pay(client, manager_headers, reservation_id, cash("100"))

    assert response.json()["receipt_number"] == "C-000001"


# --- Validation ---


@pytest.mark.parametrize(
    ("lines", "field"),
    [
        ([], "lines"),
        ([cash("0")], "lines.0.amount"),
        ([cash("-5")], "lines.0.amount"),
        ([cash("10.005")], "lines.0.amount"),
        ([cash("100", "99.99")], "lines.0.amount_received"),
        ([cash("100"), transfer("50", None)], "lines.1.reference"),
        ([cash("100"), transfer("50", "   ")], "lines.1.reference"),
        ([{"method": "card_terminal", "amount": "50"}], "lines.0.reference"),
        ([transfer("50", "x" * 61)], "lines.0.reference"),
    ],
)
async def test_invalid_lines_are_a_422_next_to_their_field(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    lines: list[dict[str, object]],
    field: str,
    session_factory: async_sessionmaker[AsyncSession],
):
    response = await pay(client, manager_headers, reservation_id, *lines)

    assert response.status_code == 422, response.text
    assert field in response.json()["details"]
    assert await scalar(session_factory, "SELECT count(*) FROM payments") == 0


async def test_cash_without_received_amount_means_no_change(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    response = await pay(
        client, manager_headers, reservation_id, {"method": "cash", "amount": "100"}
    )

    assert response.status_code == 201
    assert Decimal(response.json()["lines"][0]["change"]) == 0


async def test_the_total_cannot_exceed_the_balance(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    await pay(client, manager_headers, reservation_id, cash("2000"))

    response = await pay(client, manager_headers, reservation_id, cash("200"), transfer("201"))

    assert response.status_code == 422
    assert "lines" in response.json()["details"]
    assert "$400.00" in response.json()["details"]["lines"][0]
    exact = await pay(client, manager_headers, reservation_id, cash("200"), transfer("200"))
    assert exact.status_code == 201
    assert Decimal(exact.json()["remaining_balance"]) == 0


async def test_a_cancelled_reservation_takes_no_payments(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    async with session_factory() as session, session.begin():
        await session.execute(
            text(
                "UPDATE reservations SET status = 'cancelled', cancellation_type = 'guest_request'"
            )
        )

    response = await pay(client, manager_headers, reservation_id, cash("100"))

    assert response.status_code == 409
    assert response.json()["code"] == "reservation_not_payable"


async def test_an_unknown_reservation_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str], shift: int
):
    assert (await pay(client, manager_headers, 9999, cash("100"))).status_code == 404


# --- Concurrency ---


async def test_two_simultaneous_payments_that_together_exceed_the_balance_one_wins(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    create_location: CreateLocation,
):
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    location = await create_location("Sucursal Norte")
    await client.post(
        SHIFTS_URL, json={"location_id": location, "opening_float": "0"}, headers=receptionist
    )

    responses = await asyncio.gather(
        pay(client, manager_headers, reservation_id, cash("1500")),
        pay(client, receptionist, reservation_id, transfer("1500")),
    )

    assert sorted(response.status_code for response in responses) == [201, 422]
    loser = next(response for response in responses if response.status_code == 422)
    assert "lines" in loser.json()["details"]


# --- Receipt ---


async def test_the_receipt_can_be_read_again(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    created = (await pay(client, manager_headers, reservation_id, cash("300", "500"))).json()

    response = await client.get(f"{RECEIPTS_URL}/{created['payment_id']}", headers=manager_headers)

    assert response.status_code == 200
    again = response.json()
    assert again == {k: v for k, v in created.items() if k != "reservation_confirmed"}


async def test_the_remaining_balance_of_a_receipt_is_the_one_it_left(
    client: httpx.AsyncClient, manager_headers: dict[str, str], reservation_id: int, shift: int
):
    first = (await pay(client, manager_headers, reservation_id, cash("1000"))).json()
    await pay(client, manager_headers, reservation_id, cash("500"))

    again = await client.get(f"{RECEIPTS_URL}/{first['payment_id']}", headers=manager_headers)

    assert Decimal(again.json()["remaining_balance"]) == TOTAL - 1000


async def test_an_unknown_receipt_is_a_404(
    client: httpx.AsyncClient, manager_headers: dict[str, str]
):
    assert (await client.get(f"{RECEIPTS_URL}/9999", headers=manager_headers)).status_code == 404


async def test_printing_saves_printed_at_and_is_audited(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    payment_id = (await pay(client, manager_headers, reservation_id, cash("100"))).json()[
        "payment_id"
    ]

    response = await client.post(f"{RECEIPTS_URL}/{payment_id}/impreso", headers=manager_headers)

    assert response.status_code == 200
    assert response.json()["printed_at"].startswith("2026-01-01T08:00:00")
    assert await scalar(session_factory, "SELECT printed_at FROM payments") is not None
    assert (
        await scalar(
            session_factory, "SELECT count(*) FROM audit_logs WHERE action = 'receipt_printed'"
        )
        == 1
    )


async def test_sending_queues_the_receipt_email_for_the_guest(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    payment_id = (await pay(client, manager_headers, reservation_id, cash("100"))).json()[
        "payment_id"
    ]

    response = await client.post(f"{RECEIPTS_URL}/{payment_id}/enviar", headers=manager_headers)

    assert response.status_code == 200
    assert response.json() == {"recipient_email": NEW_GUEST["email"]}
    email = await row(
        session_factory,
        "SELECT type, recipient_email, status, payment_id, template_data->>'amount' "
        "FROM email_notifications",
    )
    assert email == ("payment_receipt", NEW_GUEST["email"], "queued", payment_id, "$100.00")
    assert (
        await scalar(
            session_factory, "SELECT count(*) FROM audit_logs WHERE action = 'receipt_sent'"
        )
        == 1
    )


async def test_sending_to_a_guest_without_email_is_a_422_in_spanish(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    rooms: Rooms,
    shift: int,
    session_factory: async_sessionmaker[AsyncSession],
):
    guest = {k: v for k, v in NEW_GUEST.items() if k != "email"}
    reservation = (
        await create_reservation(client, manager_headers, rooms.first, guest=guest)
    ).json()
    payment_id = (await pay(client, manager_headers, reservation["id"], cash("100"))).json()[
        "payment_id"
    ]

    response = await client.post(f"{RECEIPTS_URL}/{payment_id}/enviar", headers=manager_headers)

    assert response.status_code == 422
    assert response.json()["details"]["email"] == [
        "El huésped no tiene correo registrado; imprime el comprobante"
    ]
    assert await scalar(session_factory, "SELECT count(*) FROM email_notifications") == 0


# --- Permissions and tenancy ---


async def test_the_receptionist_can_charge_and_housekeeping_cannot(
    client: httpx.AsyncClient,
    create_user: CreateUser,
    create_location: CreateLocation,
    reservation_id: int,
):
    location = await create_location("Sucursal Sur")
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST, full_name="Rosa")
    await create_user(email="limpieza@hotel.mx", role=UserRole.HOUSEKEEPING, location_id=location)
    receptionist = bearer(await login(client, "recepcion@hotel.mx"))
    housekeeping = bearer(await login(client, "limpieza@hotel.mx"))
    await client.post(
        SHIFTS_URL, json={"location_id": location, "opening_float": "0"}, headers=receptionist
    )

    paid = await pay(client, receptionist, reservation_id, cash("100"))
    payment_id = paid.json()["payment_id"]

    assert paid.status_code == 201
    assert paid.json()["cashier_name"] == "Rosa"
    assert (await pay(client, housekeeping, reservation_id, cash("100"))).status_code == 403
    for method, suffix in (("GET", ""), ("POST", "/enviar"), ("POST", "/impreso")):
        response = await client.request(
            method, f"{RECEIPTS_URL}/{payment_id}{suffix}", headers=housekeeping
        )
        assert response.status_code == 403


async def test_payments_require_a_session(client: httpx.AsyncClient):
    assert (await client.post(payments_url(1), json=body(cash("1")))).status_code == 401
    assert (await client.get(f"{RECEIPTS_URL}/1")).status_code == 401


async def test_another_hotel_cannot_see_charge_or_print_the_receipt(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    reservation_id: int,
    shift: int,
    two_hotels: TwoHotels,
):
    payment_id = (await pay(client, manager_headers, reservation_id, cash("100"))).json()[
        "payment_id"
    ]
    other = bearer_header(two_hotels.a.manager.token)
    await client.post(
        SHIFTS_URL,
        json={"location_id": two_hotels.a.location_id, "opening_float": "0"},
        headers=other,
    )

    assert (await client.get(f"{RECEIPTS_URL}/{payment_id}", headers=other)).status_code == 404
    assert (
        await client.post(f"{RECEIPTS_URL}/{payment_id}/impreso", headers=other)
    ).status_code == 404
    assert (
        await client.post(f"{RECEIPTS_URL}/{payment_id}/enviar", headers=other)
    ).status_code == 404
    assert (await pay(client, other, reservation_id, cash("100"))).status_code == 404
