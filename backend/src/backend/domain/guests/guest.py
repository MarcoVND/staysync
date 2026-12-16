from dataclasses import dataclass
from datetime import date, datetime

from backend.domain.enums import ReservationStatus

MAX_GUEST_NAME_LENGTH = 150  # column `guests.full_name`
MAX_GUEST_PHONE_LENGTH = 30  # column `guests.phone`
MAX_GUEST_EMAIL_LENGTH = 160  # column `guests.email`
MAX_GUEST_ORIGIN_LENGTH = 120  # column `guests.origin`
MAX_GUEST_NOTES_LENGTH = 1000  # the column is `text`; this keeps it a short internal note
MIN_PHONE_DIGITS = 7
MAX_SEARCH_RESULTS = 50


@dataclass(frozen=True, slots=True)
class GuestValues:
    """The editable fields of a guest: what is created, edited and stored in the audit log.

    The email is optional: without it the receipt is handed over printed.
    """

    full_name: str
    phone: str
    email: str | None = None
    origin: str | None = None
    notes: str | None = None

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "full_name": self.full_name,
            "phone": self.phone,
            "email": self.email,
            "origin": self.origin,
            "notes": self.notes,
        }


@dataclass(frozen=True, slots=True)
class Guest:
    id: int
    full_name: str
    phone: str
    email: str | None
    origin: str | None
    notes: str | None
    created_at: datetime

    def values(self) -> GuestValues:
        return GuestValues(
            full_name=self.full_name,
            phone=self.phone,
            email=self.email,
            origin=self.origin,
            notes=self.notes,
        )


@dataclass(frozen=True, slots=True)
class GuestReservation:
    """One reservation of a guest, for the history: its dates span every room it holds."""

    reservation_id: int
    folio: str
    status: ReservationStatus
    check_in: date
    check_out: date
    room_codes: tuple[str, ...]
    created_at: datetime
