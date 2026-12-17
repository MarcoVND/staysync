"""Check-in of a «Confirmada» reservation (HU-18, RF-24 to RF-26).

The guest shows an identification, tells how many people stay in each room and arrives at a real
time. People above the capacity included in the room pay the extra person price: the nights of the
reservation already carry the extra people booked, so only the people added at the check-in are
charged, once, as a catalog charge (`additional_person`). Fewer people than booked refund nothing.
The check-in is complete only when nothing is left to pay.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal

from backend.domain.enums import IdDocumentType, ReservationStatus
from backend.domain.errors import ConflictError, FieldValidationError
from backend.domain.reservations.closing import hotel_local_date, is_no_show_due
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)
from backend.domain.room_types import RoomType

MAX_ID_DOCUMENT_NUMBER_LENGTH = 40  # column `reservations.id_document_number`
ID_DOCUMENT_NUMBER_REQUIRED_MESSAGE = "Captura el número de identificación"
ID_DOCUMENT_NUMBER_TOO_LONG_MESSAGE = (
    f"El número de identificación admite máximo {MAX_ID_DOCUMENT_NUMBER_LENGTH} caracteres"
)
ARRIVAL_IN_THE_FUTURE_MESSAGE = "La hora de llegada no puede ser futura"
ARRIVAL_BEFORE_CHECK_IN_DAY_MESSAGE = "La llegada no puede ser anterior al día de entrada"


class CheckInNotAllowedError(ConflictError):
    """Only a «Confirmada» reservation can check in: the API answers 409."""

    CODE = "check_in_not_allowed"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"Una reservación «{RESERVATION_STATUS_LABELS[status]}» no puede hacer check-in",
            {"status": status.value},
        )


class CheckInTooEarlyError(ConflictError):
    """The check-in day of the hotel has not started yet: the API answers 409."""

    CODE = "check_in_too_early"

    def __init__(self, check_in_date: date) -> None:
        super().__init__(
            self.CODE,
            "El check-in solo se puede hacer desde el día de entrada de la reservación",
            {"check_in_date": check_in_date.isoformat()},
        )


class BalanceDueError(ConflictError):
    """The balance is not covered: the check-in is not completed (RF-25) and the API answers 409."""

    CODE = "balance_due"

    def __init__(self, balance_due: Decimal) -> None:
        super().__init__(
            self.CODE,
            "El saldo debe estar cubierto para completar el check-in",
            {"balance_due": str(balance_due)},
        )


class RoomOutOfServiceError(ConflictError):
    """A room of the reservation is «Fuera de servicio»: it cannot be occupied, the API answers 409.

    Dirty and cleaning rooms are allowed (housekeeping comes later); the screen offers to change rooms.
    """

    CODE = "room_out_of_service"

    def __init__(self, room_codes: Sequence[str]) -> None:
        names = ", ".join(room_codes)
        noun = "La habitación" if len(room_codes) == 1 else "Las habitaciones"
        verb = "está" if len(room_codes) == 1 else "están"
        super().__init__(
            self.CODE,
            f"{noun} {names} {verb} fuera de servicio: no se puede hacer el check-in",
            {"room_codes": list(room_codes)},
        )


@dataclass(frozen=True, slots=True)
class RoomGuests:
    """The people that sleep in one room of the reservation."""

    reservation_room_id: int
    guests: int


@dataclass(frozen=True, slots=True)
class IdDocument:
    """The identification the guest presents; type and number always go together (`id_document_complete`)."""

    type: IdDocumentType
    number: str

    @classmethod
    def validated(cls, type_: IdDocumentType, number: str) -> IdDocument:
        cleaned = number.strip()
        if not cleaned:
            raise FieldValidationError("id_document_number", ID_DOCUMENT_NUMBER_REQUIRED_MESSAGE)
        if len(cleaned) > MAX_ID_DOCUMENT_NUMBER_LENGTH:
            raise FieldValidationError("id_document_number", ID_DOCUMENT_NUMBER_TOO_LONG_MESSAGE)
        return cls(type_, cleaned)


@dataclass(frozen=True, slots=True)
class NewReservationCharge:
    """A catalog charge to add to the account of the reservation, for one room."""

    reservation_id: int
    reservation_room_id: int
    extra_charge_type_id: int | None
    description: str
    quantity: int
    unit_amount: Decimal
    created_by: int


@dataclass(frozen=True, slots=True)
class CheckInRecord:
    """Everything the check-in writes, in one transaction."""

    reservation_id: int
    arrived_at: datetime
    id_document: IdDocument
    guests: tuple[RoomGuests, ...]
    charges: tuple[NewReservationCharge, ...]
    changed_by: int
    changed_at: datetime


def is_check_in_due(check_in_date: date, today: date) -> bool:
    """Check-in starts on the check-in day, the earliest arrival of the rooms, in the hotel's time zone."""
    return is_no_show_due(check_in_date, today)


def ensure_can_check_in(status: ReservationStatus, check_in_date: date, today: date) -> None:
    if ReservationAction.CHECK_IN not in allowed_actions(status):
        raise CheckInNotAllowedError(status)
    if not is_check_in_due(check_in_date, today):
        raise CheckInTooEarlyError(check_in_date)


def validated_arrival(
    arrived_at: datetime | None, now: datetime, timezone_name: str, check_in_date: date
) -> datetime:
    """The real arrival: now by default, never in the future nor before the check-in day of the hotel (422)."""
    if arrived_at is None:
        return now
    if arrived_at > now:
        raise FieldValidationError("arrived_at", ARRIVAL_IN_THE_FUTURE_MESSAGE)
    if hotel_local_date(arrived_at, timezone_name) < check_in_date:
        raise FieldValidationError("arrived_at", ARRIVAL_BEFORE_CHECK_IN_DAY_MESSAGE)
    return arrived_at.astimezone(UTC)


def additional_persons(room_type: RoomType, guests: int, already_billed: int) -> int:
    """People to charge now: those above the included capacity that no night or earlier charge covers yet."""
    return max(0, max(0, guests - room_type.included_capacity) - already_billed)
