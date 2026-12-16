from datetime import date, datetime

from pydantic import BaseModel, Field

from backend.domain.enums import ReservationStatus
from backend.domain.guests import (
    MAX_GUEST_EMAIL_LENGTH,
    MAX_GUEST_NAME_LENGTH,
    MAX_GUEST_NOTES_LENGTH,
    MAX_GUEST_ORIGIN_LENGTH,
    MAX_GUEST_PHONE_LENGTH,
    Guest,
    GuestReservation,
    GuestValues,
)

# The shape accepts a little more than the business limits: the use case answers with its own message.
SLACK = 40


class GuestResponse(BaseModel):
    id: int
    full_name: str
    phone: str
    email: str | None
    origin: str | None
    notes: str | None
    created_at: datetime

    @classmethod
    def from_guest(cls, guest: Guest) -> GuestResponse:
        return cls(
            id=guest.id,
            full_name=guest.full_name,
            phone=guest.phone,
            email=guest.email,
            origin=guest.origin,
            notes=guest.notes,
            created_at=guest.created_at,
        )


class GuestReservationResponse(BaseModel):
    reservation_id: int
    folio: str
    status: ReservationStatus
    check_in: date
    check_out: date
    room_codes: list[str]
    created_at: datetime

    @classmethod
    def from_reservation(cls, reservation: GuestReservation) -> GuestReservationResponse:
        return cls(
            reservation_id=reservation.reservation_id,
            folio=reservation.folio,
            status=reservation.status,
            check_in=reservation.check_in,
            check_out=reservation.check_out,
            room_codes=list(reservation.room_codes),
            created_at=reservation.created_at,
        )


class GuestDetailResponse(GuestResponse):
    """A guest with the history of their reservations, the newest first."""

    reservations: list[GuestReservationResponse]


class NewGuestRequest(BaseModel):
    """Shape only; the business rules (required, lengths, phone, email) live in `GuestFieldRules`."""

    full_name: str = Field(min_length=1, max_length=MAX_GUEST_NAME_LENGTH + SLACK)
    phone: str = Field(min_length=1, max_length=MAX_GUEST_PHONE_LENGTH + SLACK)
    email: str | None = Field(default=None, max_length=MAX_GUEST_EMAIL_LENGTH + SLACK)
    origin: str | None = Field(default=None, max_length=MAX_GUEST_ORIGIN_LENGTH + SLACK)
    notes: str | None = Field(default=None, max_length=MAX_GUEST_NOTES_LENGTH + SLACK)

    def to_values(self) -> GuestValues:
        return GuestValues(
            full_name=self.full_name,
            phone=self.phone,
            email=self.email,
            origin=self.origin,
            notes=self.notes,
        )


class UpdateGuestRequest(BaseModel):
    """A partial update: only the fields sent change; `null` clears the optional ones."""

    full_name: str | None = Field(
        default=None, min_length=1, max_length=MAX_GUEST_NAME_LENGTH + SLACK
    )
    phone: str | None = Field(default=None, min_length=1, max_length=MAX_GUEST_PHONE_LENGTH + SLACK)
    email: str | None = Field(default=None, max_length=MAX_GUEST_EMAIL_LENGTH + SLACK)
    origin: str | None = Field(default=None, max_length=MAX_GUEST_ORIGIN_LENGTH + SLACK)
    notes: str | None = Field(default=None, max_length=MAX_GUEST_NOTES_LENGTH + SLACK)

    def sent_changes(self) -> dict[str, object]:
        """The fields the client sent; the optional ones may be `null` (cleared), the required ones may not."""
        required = {"full_name", "phone"}
        return {
            field: getattr(self, field)
            for field in self.model_fields_set
            if field not in required or getattr(self, field) is not None
        }
