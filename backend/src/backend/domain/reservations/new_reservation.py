from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.domain.enums import ReservationSource


@dataclass(frozen=True, slots=True)
class NewReservationNight:
    """A night with the price frozen at the moment of booking."""

    night: date
    season_id: int | None
    room_rate: Decimal
    extra_persons: int
    extra_person_rate: Decimal


@dataclass(frozen=True, slots=True)
class NewReservationRoom:
    room_id: int
    check_in: date
    check_out: date
    guests: int
    nights: tuple[NewReservationNight, ...]


@dataclass(frozen=True, slots=True)
class NewReservation:
    """Everything the repository stores for a reservation in `pending_deposit`."""

    folio: str
    guest_id: int
    source: ReservationSource
    deposit_percentage: Decimal
    hold_expires_at: datetime
    created_by: int
    rooms: tuple[NewReservationRoom, ...]
