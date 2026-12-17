"""Closing a reservation before the stay (HU-16, RF-21, RF-23): cancellation and No-show.

Both free the rooms and leave the reservation in a final status (see `status.py`). The deposit
is never refunded or deleted: the payments stay as they were.
"""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)

MAX_CLOSING_REASON_LENGTH = 255  # column `reservation_status_history.reason`
REASON_TOO_LONG_MESSAGE = f"El motivo admite máximo {MAX_CLOSING_REASON_LENGTH} caracteres"
CANCELLATION_CONFIRMATION_MESSAGE = "Confirma que quieres cancelar la reservación"
NO_SHOW_CONFIRMATION_MESSAGE = "Confirma que quieres marcar la reservación como No-show"
NO_SHOW_REASON = "El huésped no llegó el día de entrada"


class ReservationNotCancellableError(ConflictError):
    """Only «Pendiente de anticipo» and «Confirmada» can be cancelled: the API answers 409."""

    CODE = "reservation_not_cancellable"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no se puede cancelar",
            {"status": status.value},
        )


class NoShowNotAllowedError(ConflictError):
    """Only a «Confirmada» reservation can be marked as No-show: the API answers 409."""

    CODE = "no_show_not_allowed"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no se puede marcar como No-show",
            {"status": status.value},
        )


class NoShowTooEarlyError(ConflictError):
    """The check-in day of the hotel has not started yet: the API answers 409."""

    CODE = "no_show_too_early"

    def __init__(self, check_in_date: date) -> None:
        super().__init__(
            self.CODE,
            "Solo se puede marcar No-show desde el día de entrada de la reservación",
            {"check_in_date": check_in_date.isoformat()},
        )


def hotel_local_date(moment: datetime, timezone_name: str) -> date:
    """The calendar day it is at the hotel at `moment` (an aware datetime)."""
    return moment.astimezone(ZoneInfo(timezone_name)).date()


def is_no_show_due(check_in_date: date, today: date) -> bool:
    """No-show starts on the check-in day, the earliest arrival of the rooms, in the hotel's time zone."""
    return today >= check_in_date


def ensure_can_cancel(status: ReservationStatus) -> None:
    if ReservationAction.CANCEL not in allowed_actions(status):
        raise ReservationNotCancellableError(status)


def ensure_can_mark_no_show(status: ReservationStatus, check_in_date: date, today: date) -> None:
    if ReservationAction.MARK_NO_SHOW not in allowed_actions(status):
        raise NoShowNotAllowedError(status)
    if not is_no_show_due(check_in_date, today):
        raise NoShowTooEarlyError(check_in_date)
