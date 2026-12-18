from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.domain.cash.cash_shift import CashShift
from backend.domain.enums import PaymentConcept, PaymentMethod

ZERO = Decimal("0.00")


def cash_difference(counted_cash: Decimal, expected_cash: Decimal) -> Decimal:
    """What the counted cash is above (positive) or below (negative: money is missing) the expected cash."""
    return counted_cash - expected_cash


@dataclass(frozen=True, slots=True)
class CashShiftSummary:
    """The cut of a shift, as `v_cash_shift_summary` computes it: totals by method, expected and counted cash."""

    opening_float: Decimal
    cash_total: Decimal
    transfer_total: Decimal
    terminal_total: Decimal
    expected_cash: Decimal
    counted_cash: Decimal | None
    cash_difference: Decimal | None

    @property
    def total_collected(self) -> Decimal:
        return self.cash_total + self.transfer_total + self.terminal_total


@dataclass(frozen=True, slots=True)
class ShiftPaymentLine:
    method: PaymentMethod
    amount: Decimal


@dataclass(frozen=True, slots=True)
class ShiftPayment:
    """A payment received in the shift: what the cut lists (deposits, balances and extra charges settled)."""

    payment_id: int
    receipt_number: str
    created_at: datetime
    reservation_id: int
    folio: str
    concept: PaymentConcept
    lines: Sequence[ShiftPaymentLine]

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)


@dataclass(frozen=True, slots=True)
class CashShiftDetail:
    shift: CashShift
    summary: CashShiftSummary
    payments: Sequence[ShiftPayment]


@dataclass(frozen=True, slots=True)
class CashShiftFilters:
    """History filters; the dates are days of the hotel (its time zone) on which the shift was closed."""

    user_id: int | None = None
    location_id: int | None = None
    date_from: date | None = None
    date_to: date | None = None


@dataclass(frozen=True, slots=True)
class CashCutRow:
    """One closed shift of the history with its summary."""

    shift_id: int
    user_id: int
    user_name: str
    location_id: int
    location_name: str
    opened_at: datetime
    closed_at: datetime
    summary: CashShiftSummary
