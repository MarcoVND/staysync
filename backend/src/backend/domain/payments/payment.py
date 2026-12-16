from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.domain.enums import PaymentConcept, PaymentMethod, ReservationStatus
from backend.domain.errors import ConflictError

ZERO = Decimal("0.00")

# A reservation can be charged while it is alive: before the stay, during it and until check-out.
PAYABLE_RESERVATION_STATUSES = frozenset(
    {ReservationStatus.PENDING_DEPOSIT, ReservationStatus.CONFIRMED, ReservationStatus.IN_HOUSE}
)

PAYMENT_CONCEPT_LABELS: dict[PaymentConcept, str] = {
    PaymentConcept.DEPOSIT: "Anticipo",
    PaymentConcept.BALANCE: "Saldo de hospedaje",
    PaymentConcept.SETTLEMENT: "Liquidación",
}
PAYMENT_METHOD_LABELS: dict[PaymentMethod, str] = {
    PaymentMethod.CASH: "Efectivo",
    PaymentMethod.TRANSFER: "Transferencia",
    PaymentMethod.CARD_TERMINAL: "Terminal",
}


@dataclass(frozen=True, slots=True)
class PaymentLine:
    """One method of a payment. `amount` is what is applied to the account; cash also keeps what was handed over."""

    method: PaymentMethod
    amount: Decimal
    amount_received: Decimal | None = None
    reference: str | None = None

    @property
    def change(self) -> Decimal:
        """What is given back to the guest: only cash can have it."""
        if self.amount_received is None:
            return ZERO
        return self.amount_received - self.amount


@dataclass(frozen=True, slots=True)
class NewPayment:
    reservation_id: int
    cash_shift_id: int
    concept: PaymentConcept
    receipt_number: str
    created_at: datetime
    lines: Sequence[PaymentLine]


@dataclass(frozen=True, slots=True)
class ReservationAccount:
    """What a reservation owes and has paid (`v_reservation_account`), read with the reservation locked."""

    reservation_id: int
    folio: str
    status: ReservationStatus
    guest_id: int
    check_in_date: date
    check_out_date: date
    deposit_required: Decimal
    paid_total: Decimal
    balance_due: Decimal

    @property
    def is_payable(self) -> bool:
        return self.status in PAYABLE_RESERVATION_STATUSES

    def is_confirmed_by(self, amount: Decimal) -> bool:
        """A reservation waiting for its deposit is confirmed when what is paid, plus `amount`, covers it."""
        return (
            self.status is ReservationStatus.PENDING_DEPOSIT
            and self.paid_total + amount >= self.deposit_required
        )


@dataclass(frozen=True, slots=True)
class Receipt:
    """The receipt of a payment with everything it prints (HU-21)."""

    payment_id: int
    reservation_id: int
    receipt_number: str
    hotel_name: str
    location_name: str
    issued_at: datetime
    printed_at: datetime | None
    folio: str
    guest_name: str
    guest_email: str | None
    concept: PaymentConcept
    cashier_name: str
    lines: Sequence[PaymentLine]
    remaining_balance: Decimal

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)

    @property
    def change_total(self) -> Decimal:
        return sum((line.change for line in self.lines), ZERO)

    @property
    def methods_label(self) -> str:
        methods = dict.fromkeys(line.method for line in self.lines)
        return ", ".join(PAYMENT_METHOD_LABELS[method] for method in methods)


class NoOpenShiftError(ConflictError):
    """Nobody can charge without an open cash shift (RF-36): the screen offers to open one."""

    CODE = "no_open_shift"
    MESSAGE = "Abre un turno de caja para poder cobrar"

    def __init__(self) -> None:
        super().__init__(self.CODE, self.MESSAGE)


class ReservationNotPayableError(ConflictError):
    """The reservation is cancelled, finished or a no-show: it takes no more payments."""

    CODE = "reservation_not_payable"
    MESSAGE = "La reservación ya no admite cobros"

    def __init__(self) -> None:
        super().__init__(self.CODE, self.MESSAGE)
