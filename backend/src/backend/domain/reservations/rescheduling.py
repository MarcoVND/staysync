"""Rescheduling a reservation inside the validity of its deposit (HU-17, RF-22).

A «Confirmada» reservation keeps its guest and its deposit when it moves to other dates, but only
while the validity of the policy (`reschedule_validity_value` + unit) has not run out.

- The deadline is the hotel's calendar day of `confirmed_at` plus the validity (days, or calendar
  months with the day clamped to the end of a shorter month). The deadline day itself is still valid.
- The validity limits EVERY NIGHT of the new stay: the last night (check-out minus one day) must be
  on or before the deadline, so the latest check-out is the day after the deadline. A guest who
  sleeps the deadline night leaves the next morning.
- The new check-in cannot be before today, in the hotel's time zone.
- Once today is past the deadline nothing can be rescheduled.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from backend.domain.availability import StayRange
from backend.domain.emails import format_date
from backend.domain.enums import ReservationStatus, ValidityUnit
from backend.domain.errors import ConflictError, DomainError
from backend.domain.reservations.closing import hotel_local_date
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)


class ReservationNotReschedulableError(ConflictError):
    """Only a «Confirmada» reservation can be rescheduled: the API answers 409."""

    CODE = "reservation_not_reschedulable"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no se puede reprogramar",
            {"status": status.value},
        )


class OutsideValidityError(DomainError):
    """The new dates fall outside the validity of the deposit, or the validity already ended: the API answers 422."""

    CODE = "outside_validity"

    def __init__(self, window: ReschedulingWindow) -> None:
        super().__init__(window.deadline)
        self.window = window
        if window.is_expired:
            self.message = (
                f"La vigencia del anticipo terminó el {format_date(window.deadline)}: "
                "ya no se puede reprogramar esta reservación."
            )
        else:
            self.message = (
                "Las nuevas fechas deben quedar dentro de la vigencia del anticipo: "
                f"entrada desde el {format_date(window.earliest_check_in)} y salida "
                f"a más tardar el {format_date(window.latest_check_out)} "
                f"(la última noche, el {format_date(window.deadline)})."
            )


@dataclass(frozen=True, slots=True)
class ReschedulingWindow:
    """The dates a reservation may be rescheduled to, as of `today` at the hotel."""

    confirmed_at: datetime
    deadline: date  # the last day of the validity (inclusive), also the last night allowed
    today: date

    @property
    def is_expired(self) -> bool:
        return self.today > self.deadline

    @property
    def earliest_check_in(self) -> date:
        return self.today

    @property
    def latest_check_out(self) -> date:
        return self.deadline + timedelta(days=1)

    def allows(self, stay: StayRange) -> bool:
        return (
            not self.is_expired
            and stay.check_in >= self.earliest_check_in
            and stay.check_out <= self.latest_check_out
        )

    def ensure_allows(self, stay: StayRange) -> None:
        if not self.allows(stay):
            raise OutsideValidityError(self)


def ensure_can_reschedule(status: ReservationStatus) -> None:
    """Only «Confirmada» (the `reschedule` action of the state machine)."""
    if ReservationAction.RESCHEDULE not in allowed_actions(status):
        raise ReservationNotReschedulableError(status)


def validity_deadline(
    confirmed_at: datetime, value: int, unit: ValidityUnit, timezone_name: str
) -> date:
    """The last day of the validity: the day it was confirmed at the hotel plus `value` days or months."""
    confirmed_on = hotel_local_date(confirmed_at, timezone_name)
    if unit is ValidityUnit.DAY:
        return confirmed_on + timedelta(days=value)
    return _add_months(confirmed_on, value)


def rescheduling_window(
    confirmed_at: datetime, value: int, unit: ValidityUnit, timezone_name: str, now: datetime
) -> ReschedulingWindow:
    return ReschedulingWindow(
        confirmed_at=confirmed_at,
        deadline=validity_deadline(confirmed_at, value, unit, timezone_name),
        today=now.astimezone(ZoneInfo(timezone_name)).date(),
    )


def _add_months(day: date, months: int) -> date:
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))
