"""Check-out of a reservation «En estancia» (HU-20, RF-28 to RF-30).

The receptionist sees the full account (lodging, extra charges, payments), settles whatever is left
and closes the stay. The reservation becomes «Finalizada», its rooms «Sucia» and housekeeping gets one
open cleaning task per room. A check-out after the hotel's check-out time suggests the late check-out
charge of the catalog; the system never adds it by itself.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError
from backend.domain.extra_charges import ExtraCharge
from backend.domain.reservations.check_in import BalanceDueError
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)


class CheckOutNotAllowedError(ConflictError):
    """Only a reservation «En estancia» can check out: the API answers 409."""

    CODE = "check_out_not_allowed"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no puede hacer check-out",
            {"status": status.value},
        )


class CheckOutBalanceDueError(BalanceDueError):
    """The account is not settled (balance different from $0): the check-out is refused with 409."""

    MESSAGE = "El saldo debe ser $0.00 para hacer el check-out: cobra el saldo pendiente antes"


@dataclass(frozen=True, slots=True)
class LateCheckoutSuggestion:
    """The catalog charge the screen offers when the guest leaves late, with its suggested amount."""

    extra_charge_type_id: int
    name: str
    suggested_amount: Decimal


@dataclass(frozen=True, slots=True)
class CheckOutRecord:
    """Everything the check-out writes, in one transaction."""

    reservation_id: int
    checked_out_at: datetime
    changed_by: int
    changed_at: datetime


@dataclass(frozen=True, slots=True)
class OpenedCleaningTask:
    """A new `pending` task with where it is: the location decides who is told (HU-26)."""

    task_id: int
    room_id: int
    room_code: str
    location_id: int
    location_name: str


@dataclass(frozen=True, slots=True)
class CheckOutResult:
    """The rooms left «Sucia» and, of them, the ones that got a new cleaning task (the others reused the open one)."""

    dirty_room_ids: tuple[int, ...]
    new_tasks: tuple[OpenedCleaningTask, ...]

    @property
    def new_task_room_ids(self) -> tuple[int, ...]:
        return tuple(task.room_id for task in self.new_tasks)


def ensure_can_check_out(status: ReservationStatus, balance_due: Decimal) -> None:
    if ReservationAction.CHECK_OUT not in allowed_actions(status):
        raise CheckOutNotAllowedError(status)
    if balance_due != 0:
        raise CheckOutBalanceDueError(balance_due)


def is_late_check_out(
    now: datetime, check_out_date: date, check_out_time: time, timezone_name: str
) -> bool:
    """Past `check_out_time` of the departure day, or on a later day, on the clock of the hotel's time zone."""
    local_now = now.astimezone(ZoneInfo(timezone_name)).replace(tzinfo=None)
    return local_now > datetime.combine(check_out_date, check_out_time)


def late_checkout_suggestion(
    *,
    status: ReservationStatus,
    charge_type: ExtraCharge | None,
    charged_type_ids: Collection[int | None],
    now: datetime,
    check_out_date: date,
    check_out_time: time,
    timezone_name: str,
) -> LateCheckoutSuggestion | None:
    """The late check-out charge to offer, or None.

    Only for a stay in progress that is late, when the hotel's catalog has the system charge, it is
    active and the account does not carry it yet.
    """
    if status is not ReservationStatus.IN_HOUSE:
        return None
    if charge_type is None or not charge_type.is_active or charge_type.id in charged_type_ids:
        return None
    if not is_late_check_out(now, check_out_date, check_out_time, timezone_name):
        return None
    return LateCheckoutSuggestion(charge_type.id, charge_type.name, charge_type.suggested_amount)
