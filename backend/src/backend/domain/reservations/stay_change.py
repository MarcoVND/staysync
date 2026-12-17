"""Changing the stay of a reservation (HU-15, RF-20): who may do it, what it costs and how it is told."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from backend.domain.emails import format_date, format_pesos
from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError, DomainError
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)

NOTHING_CHANGED_SUMMARY = "Se actualizaron los datos de tu estancia."


class ReservationNotModifiableError(ConflictError):
    """The status of the reservation does not allow changing its stay: the API answers 409."""

    CODE = "reservation_not_modifiable"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no se puede modificar",
            {"status": status.value},
        )


class TotalBelowPaidError(DomainError):
    """The new total is lower than what the guest already paid: the API answers 422.

    There are no refunds in StaySync, so a change that would leave the guest with a credit is refused.
    """

    CODE = "total_below_paid"

    def __init__(self, new_total: Decimal, paid_total: Decimal) -> None:
        super().__init__(new_total, paid_total)
        self.new_total = new_total
        self.paid_total = paid_total
        self.message = (
            f"El nuevo total ({format_pesos(new_total)}) es menor a lo ya pagado "
            f"({format_pesos(paid_total)}). No se pueden hacer reembolsos: "
            "elige una estancia que cueste al menos lo pagado."
        )


def ensure_stay_can_change(status: ReservationStatus) -> None:
    """Only «Pendiente de anticipo» and «Confirmada» allow it (the `modify` action of the state machine)."""
    if ReservationAction.MODIFY not in allowed_actions(status):
        raise ReservationNotModifiableError(status)


@dataclass(frozen=True, slots=True)
class StayChangeComparison:
    """The reservation before and after the change: what the screen shows and the audit log keeps.

    Totals are the lodging of the nights (the base of the deposit, like `v_reservation_account`).
    The deposit percentage is the one copied into the reservation, so it never changes here.
    """

    previous_total: Decimal
    new_total: Decimal
    previous_deposit_required: Decimal
    new_deposit_required: Decimal
    paid_total: Decimal

    @property
    def difference(self) -> Decimal:
        return self.new_total - self.previous_total

    @property
    def deposit_shortfall(self) -> Decimal:
        """What is still missing to cover the new deposit (zero when it is covered)."""
        return max(self.new_deposit_required - self.paid_total, Decimal("0.00"))

    @property
    def deposit_is_covered(self) -> bool:
        return self.deposit_shortfall == 0

    def ensure_not_below_paid(self) -> None:
        """Raises TotalBelowPaidError: nothing is refunded, so the new total must cover what is paid."""
        if self.new_total < self.paid_total:
            raise TotalBelowPaidError(self.new_total, self.paid_total)


@dataclass(frozen=True, slots=True)
class StayPlacement:
    """A room of a stay: where, when and how many people."""

    room_code: str
    check_in: date
    check_out: date
    guests: int


def describe_stay_change(
    before: Sequence[StayPlacement], after: Sequence[StayPlacement], new_total: Decimal
) -> str:
    """The sentence of the email «reservation changed»: only what changed, in Spanish."""
    parts = []
    if _span(before) != _span(after):
        check_in, check_out = _span(after)
        parts.append(f"Fechas: del {format_date(check_in)} al {format_date(check_out)}")
    if _codes(before) != _codes(after):
        parts.append(f"Habitaciones: {', '.join(_codes(after))}")
    if sum(room.guests for room in before) != sum(room.guests for room in after):
        parts.append(f"Personas: {sum(room.guests for room in after)}")
    if not parts:
        return NOTHING_CHANGED_SUMMARY
    parts.append(f"Nuevo total: {format_pesos(new_total)}")
    return "; ".join(parts) + "."


def _span(placements: Sequence[StayPlacement]) -> tuple[date, date]:
    return min(p.check_in for p in placements), max(p.check_out for p in placements)


def _codes(placements: Sequence[StayPlacement]) -> list[str]:
    return sorted(p.room_code for p in placements)
