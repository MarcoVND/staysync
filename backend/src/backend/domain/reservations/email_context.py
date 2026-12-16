from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True, slots=True)
class ReservationEmailStay:
    """One active room of the reservation, with the dates it is booked for."""

    room_code: str
    room_type_name: str
    location_name: str
    check_in_date: date
    check_out_date: date


@dataclass(frozen=True, slots=True)
class ReservationEmailContext:
    """Everything the emails to the guest say about a reservation, read in the transaction that changes it (HU-29)."""

    reservation_id: int
    folio: str
    guest_name: str
    guest_email: str | None
    stays: Sequence[ReservationEmailStay]
    total: Decimal
    paid_total: Decimal
    balance_due: Decimal

    @property
    def check_in_date(self) -> date:
        return min(stay.check_in_date for stay in self.stays)

    @property
    def check_out_date(self) -> date:
        return max(stay.check_out_date for stay in self.stays)

    @property
    def location_names(self) -> list[str]:
        return list(dict.fromkeys(stay.location_name for stay in self.stays))
