"""The rules of HU-21 without a database: lines, change, balance, confirmation and email."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.application.emails import GuestNotifier
from backend.application.payments import (
    GetReceipt,
    RegisterPayment,
    RegisterPaymentCommand,
    SendReceiptByEmail,
    SendReceiptByEmailCommand,
)
from backend.domain.emails import NewEmail
from backend.domain.enums import EmailType, PaymentConcept, PaymentMethod, ReservationStatus
from backend.domain.errors import FieldValidationError, ResourceNotFoundError
from backend.domain.payments import (
    NewPayment,
    NoOpenShiftError,
    PaymentLine,
    Receipt,
    ReservationAccount,
    ReservationNotPayableError,
    validated_payment_lines,
)
from backend.domain.ports import EmailQueue, PaymentRepository
from tests.unit.fakes import (
    FakeClock,
    FakeHotelProfileReader,
    InMemoryCashShiftRepository,
    RecordingAuditLog,
)
from tests.unit.guest_notifier_fakes import InMemoryReservationEmailContexts, sample_context
from tests.unit.policy_fakes import InMemoryHotelPoliciesRepository
from tests.unit.test_reservations_use_cases import (
    InMemoryReservationRepository,
    InMemoryRoomBookingRepository,
    SequentialNumbers,
)

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
CASH, TRANSFER, TERMINAL = PaymentMethod.CASH, PaymentMethod.TRANSFER, PaymentMethod.CARD_TERMINAL


def line(
    method: PaymentMethod, amount: str, received: str | None = None, reference: str | None = None
):
    return PaymentLine(method, Decimal(amount), Decimal(received) if received else None, reference)


# --- Lines ---


def test_cash_change_is_what_was_received_minus_the_amount():
    lines = validated_payment_lines([line(CASH, "350", "500")])

    assert lines[0].change == Decimal("150.00")
    assert lines[0].amount_received == Decimal("500.00")


def test_cash_without_received_amount_takes_the_exact_amount():
    lines = validated_payment_lines([line(CASH, "350")])

    assert lines[0].amount_received == Decimal("350.00")
    assert lines[0].change == 0


def test_only_cash_has_change_and_it_never_keeps_a_reference():
    lines = validated_payment_lines(
        [line(CASH, "10", "20", "ignored"), line(TRANSFER, "5", "99", " SPEI 1 ")]
    )

    assert lines[0].reference is None
    assert lines[1].amount_received is None
    assert lines[1].change == 0
    assert lines[1].reference == "SPEI 1"


@pytest.mark.parametrize(
    ("lines", "field"),
    [
        ([], "lines"),
        ([line(CASH, "1")] * 11, "lines"),
        ([line(CASH, "0")], "lines.0.amount"),
        ([line(CASH, "1.234")], "lines.0.amount"),
        ([line(CASH, "100000000")], "lines.0.amount"),
        ([line(CASH, "5", "4.99")], "lines.0.amount_received"),
        ([line(TERMINAL, "5")], "lines.0.reference"),
        ([line(CASH, "5"), line(TRANSFER, "5", reference="")], "lines.1.reference"),
    ],
)
def test_invalid_lines_name_their_field(lines: list[PaymentLine], field: str):
    with pytest.raises(FieldValidationError) as error:
        validated_payment_lines(lines)

    assert error.value.field == field


# --- The account ---


def account(**changes: object) -> ReservationAccount:
    return replace(
        ReservationAccount(
            reservation_id=1,
            folio="R-000001",
            status=ReservationStatus.PENDING_DEPOSIT,
            guest_id=1,
            check_in_date=date(2026, 3, 10),
            check_out_date=date(2026, 3, 13),
            deposit_required=Decimal("1200.00"),
            paid_total=Decimal("0.00"),
            balance_due=Decimal("2400.00"),
        ),
        **changes,  # type: ignore[arg-type]
    )


def test_the_deposit_is_covered_exactly_or_above_not_below():
    assert account().is_confirmed_by(Decimal("1200.00"))
    assert not account().is_confirmed_by(Decimal("1199.99"))
    assert account(paid_total=Decimal("700")).is_confirmed_by(Decimal("500"))


def test_only_a_reservation_waiting_for_its_deposit_is_confirmed_by_a_payment():
    assert not account(status=ReservationStatus.CONFIRMED).is_confirmed_by(Decimal("5000"))


# --- Use cases ---


class InMemoryPaymentRepository(PaymentRepository):
    def __init__(self, reservation: ReservationAccount | None) -> None:
        self.reservation = reservation
        self.saved: list[NewPayment] = []
        self.printed: dict[int, datetime] = {}

    async def lock_reservation_account(self, reservation_id: int) -> ReservationAccount | None:
        return self.reservation

    async def add(self, new_payment: NewPayment) -> int:
        self.saved.append(new_payment)
        return len(self.saved)

    async def get_receipt(self, payment_id: int) -> Receipt | None:
        if payment_id > len(self.saved):
            return None
        payment = self.saved[payment_id - 1]
        guest_email = self.guest_email
        return Receipt(
            payment_id=payment_id,
            reservation_id=payment.reservation_id,
            receipt_number=payment.receipt_number,
            hotel_name="Hotel Real del Gorrión",
            location_name="Centro",
            issued_at=payment.created_at,
            printed_at=self.printed.get(payment_id),
            folio="R-000001",
            guest_name="Lucía Pérez",
            guest_email=guest_email,
            concept=payment.concept,
            cashier_name="Rosa",
            lines=payment.lines,
            remaining_balance=Decimal("0.00"),
        )

    guest_email: str | None = "lucia@correo.mx"

    async def mark_printed(self, payment_id: int, printed_at: datetime) -> None:
        self.printed[payment_id] = printed_at


class RecordingEmailQueue(EmailQueue):
    def __init__(self) -> None:
        self.emails: list[NewEmail] = []

    async def enqueue(self, email: NewEmail) -> int:
        self.emails.append(email)
        return len(self.emails)


class ReceiptNumbers(SequentialNumbers):
    async def next_receipt_number(self, hotel_id: int) -> str:
        self.asked_for.append(hotel_id)
        return f"C-{len(self.asked_for):06d}"


class Cashier:
    def __init__(self, with_shift: bool = True, reservation: ReservationAccount | None = None):
        self.shifts = InMemoryCashShiftRepository()
        self.payments = InMemoryPaymentRepository(reservation or account())
        self.reservations = ConfirmingReservations()
        self.contexts = InMemoryReservationEmailContexts()
        self.numbers = ReceiptNumbers()
        self.emails = RecordingEmailQueue()
        self.audit = RecordingAuditLog()
        self.with_shift = with_shift
        self.register = RegisterPayment(
            self.shifts,
            self.payments,
            self.reservations,
            self.numbers,
            GuestNotifier(self.contexts, InMemoryHotelPoliciesRepository(), self.emails),
            self.audit,
            FakeClock(NOW),
        )

    async def charge(self, *lines: PaymentLine, concept: PaymentConcept = PaymentConcept.DEPOSIT):
        if self.with_shift and not self.shifts.shifts:
            await self.shifts.open(7, 1, Decimal("0"), NOW)
        return await self.register.execute(RegisterPaymentCommand(1, 7, 1, concept, lines))


class ConfirmingReservations(InMemoryReservationRepository):
    def __init__(self) -> None:
        super().__init__(InMemoryRoomBookingRepository())
        self.confirmed: list[tuple[int, datetime, int]] = []

    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        self.confirmed.append((reservation_id, confirmed_at, changed_by))


@pytest.fixture
def cashier() -> Cashier:
    return Cashier()


async def test_without_an_open_shift_nothing_is_charged():
    cashier = Cashier(with_shift=False)

    with pytest.raises(NoOpenShiftError):
        await cashier.charge(line(CASH, "100"))

    assert cashier.payments.saved == []


async def test_the_payment_is_saved_with_shift_number_clock_and_audit(cashier: Cashier):
    result = await cashier.charge(line(CASH, "100", "150"), line(TRANSFER, "50", reference="A1"))

    saved = cashier.payments.saved[0]
    assert (saved.cash_shift_id, saved.receipt_number, saved.created_at) == (1, "C-000001", NOW)
    assert result.receipt.total == Decimal("150.00")
    assert result.receipt.change_total == Decimal("50.00")
    assert result.receipt.methods_label == "Efectivo, Transferencia"
    assert [entry.action for entry in cashier.audit.entries] == ["payment_registered"]


async def test_a_total_above_the_balance_is_refused_before_taking_a_number(cashier: Cashier):
    cashier.payments.reservation = account(balance_due=Decimal("100.00"))

    with pytest.raises(FieldValidationError) as error:
        await cashier.charge(line(CASH, "60"), line(CASH, "40.01"))

    assert error.value.field == "lines"
    assert "$100.00" in error.value.message
    assert cashier.numbers.asked_for == []


async def test_a_dead_reservation_is_not_payable(cashier: Cashier):
    cashier.payments.reservation = account(status=ReservationStatus.CANCELLED)

    with pytest.raises(ReservationNotPayableError):
        await cashier.charge(line(CASH, "10"))


async def test_a_missing_reservation_is_not_found(cashier: Cashier):
    cashier.payments.reservation = None

    with pytest.raises(ResourceNotFoundError):
        await cashier.charge(line(CASH, "10"))


async def test_covering_the_deposit_confirms_and_queues_the_confirmation_email(cashier: Cashier):
    result = await cashier.charge(line(CASH, "1200"))

    assert result.reservation_confirmed
    assert cashier.reservations.confirmed == [(1, NOW, 7)]
    [email] = cashier.emails.emails
    assert email.email_type is EmailType.RESERVATION_CONFIRMED
    assert email.recipient_email == "lucia@correo.mx"
    assert email.reservation_id == 1
    assert email.template_data["check_in_date"] == "10 de marzo de 2026"
    assert [entry.action for entry in cashier.audit.entries] == [
        "payment_registered",
        "reservation_confirmed",
    ]


async def test_a_partial_payment_does_not_confirm(cashier: Cashier):
    result = await cashier.charge(line(CASH, "1199.99"))

    assert not result.reservation_confirmed
    assert cashier.reservations.confirmed == []
    assert cashier.emails.emails == []


async def test_confirming_a_guest_without_email_queues_nothing(cashier: Cashier):
    cashier.contexts.context = sample_context(guest_email=None)

    result = await cashier.charge(line(CASH, "1200"))

    assert result.reservation_confirmed
    assert cashier.emails.emails == []


async def test_the_receipt_email_carries_display_ready_values(cashier: Cashier):
    await cashier.charge(line(CASH, "1234.5"), line(TRANSFER, "10", reference="X"))
    queue = RecordingEmailQueue()
    send = SendReceiptByEmail(cashier.payments, FakeHotelProfileReader(), queue, cashier.audit)

    recipient = await send.execute(SendReceiptByEmailCommand(1, 7))

    assert recipient == "lucia@correo.mx"
    data = queue.emails[0].template_data
    assert queue.emails[0].payment_id == 1
    assert data["amount"] == "$1,244.50"
    assert data["payment_concept"] == "Anticipo"
    assert data["receipt_number"] == "C-000001"
    assert data["hotel_name"] == "Hotel Real del Gorrión"
    assert data["location_name"] == "Centro"
    assert data["lines"] == [
        {"label": "Efectivo", "value": "$1,234.50"},
        {"label": "Transferencia (X)", "value": "$10.00"},
    ]
    assert data["change"] == "$0.00"
    assert data["remaining_balance"] == "$0.00"
    assert data["paid_at"] == "1 de enero de 2026, 02:00"
    assert cashier.audit.entries[-1].action == "receipt_sent"


async def test_the_receipt_cannot_be_emailed_to_a_guest_without_email(cashier: Cashier):
    await cashier.charge(line(CASH, "10"))
    cashier.payments.guest_email = None
    queue = RecordingEmailQueue()
    send = SendReceiptByEmail(cashier.payments, FakeHotelProfileReader(), queue, cashier.audit)

    with pytest.raises(FieldValidationError) as error:
        await send.execute(SendReceiptByEmailCommand(1, 7))

    assert error.value.field == "email"
    assert queue.emails == []


async def test_an_unknown_receipt_is_not_found(cashier: Cashier):
    with pytest.raises(ResourceNotFoundError):
        await GetReceipt(cashier.payments).execute(99)
