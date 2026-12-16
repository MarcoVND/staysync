from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from backend.domain.availability.stay import StayRange
from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.room_types import RoomType
from backend.domain.rooms import Room


@dataclass(frozen=True, slots=True)
class RoomBooking:
    """One room held by a reservation for `[check_in, check_out)`.

    Whether it still holds the room is decided only by `released_at` (empty = it blocks), exactly
    like the `reservation_rooms_no_overlap` constraint of the database. The status of the
    reservation does not matter here: cancelled, no-show and expired holds have `released_at`, and
    a finished stay keeps blocking its own dates (the history stays visible in the calendar).
    """

    room_id: int
    reservation_id: int
    folio: str
    status: ReservationStatus
    guest_name: str
    check_in: date
    check_out: date
    released_at: datetime | None = None

    @property
    def holds_room(self) -> bool:
        return self.released_at is None


def blocks_stay(booking: RoomBooking, stay: StayRange) -> bool:
    return booking.holds_room and stay.overlaps(booking.check_in, booking.check_out)


def is_room_available(
    room: Room,
    room_type: RoomType,
    bookings: Iterable[RoomBooking],
    stay: StayRange,
    guests: int,
) -> bool:
    """Whether `room` can host `guests` people for the whole `stay` (HU-12).

    Free means: the room and its type are active, the room is not out of service, its maximum
    capacity covers the people, and no reservation that still holds it shares a night with the stay.
    `bookings` are the ones of this room. Occupied/dirty/cleaning are operational states of today,
    not blocks: what blocks a future night is a reservation.
    """
    if not room.is_active or not room_type.is_active:
        return False
    if room.status is RoomStatus.OUT_OF_SERVICE:
        return False
    if guests > room_type.max_capacity:
        return False
    return not any(blocks_stay(booking, stay) for booking in bookings)


def group_by_room(bookings: Sequence[RoomBooking]) -> dict[int, list[RoomBooking]]:
    grouped: dict[int, list[RoomBooking]] = {}
    for booking in bookings:
        grouped.setdefault(booking.room_id, []).append(booking)
    return grouped
