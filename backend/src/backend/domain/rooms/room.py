from dataclasses import dataclass

from backend.domain.enums import ReservationStatus, RoomCategory, RoomStatus

MAX_ROOM_CODE_LENGTH = 30  # column `rooms.code`
MAX_ROOM_NOTES_LENGTH = 1000  # the column is `text`; this keeps it a short internal note

# The reservations that still hold a room: pending the deposit, confirmed or in the house.
# Completed, cancelled and no-show ones have let it go. They block deactivating or moving a room.
ALIVE_RESERVATION_STATUSES = (
    ReservationStatus.PENDING_DEPOSIT,
    ReservationStatus.CONFIRMED,
    ReservationStatus.IN_HOUSE,
)


@dataclass(frozen=True, slots=True)
class RoomValues:
    """The editable fields of a room: what is created, edited and stored in the audit log.

    The operational `status` is not here: it changes through check-in/out, housekeeping and
    maintenance, never from the room form.
    """

    code: str
    location_id: int
    room_type_id: int
    notes: str | None
    is_active: bool = True

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "code": self.code,
            "location_id": self.location_id,
            "room_type_id": self.room_type_id,
            "notes": self.notes,
            "is_active": self.is_active,
        }


@dataclass(frozen=True, slots=True)
class RoomLocationSummary:
    id: int
    name: str


@dataclass(frozen=True, slots=True)
class RoomTypeSummary:
    """The room type of a room. `category` only labels (room or apartment); no rule reads it."""

    id: int
    name: str
    category: RoomCategory


@dataclass(frozen=True, slots=True)
class Room:
    id: int
    code: str
    location: RoomLocationSummary
    room_type: RoomTypeSummary
    status: RoomStatus
    is_active: bool
    notes: str | None

    def values(self) -> RoomValues:
        return RoomValues(
            code=self.code,
            location_id=self.location.id,
            room_type_id=self.room_type.id,
            notes=self.notes,
            is_active=self.is_active,
        )


@dataclass(frozen=True, slots=True)
class RoomFilters:
    location_id: int | None = None
    room_type_id: int | None = None
    status: RoomStatus | None = None
    include_inactive: bool = False


@dataclass(frozen=True, slots=True)
class BlockingReservation:
    """A reservation that holds a room in the future: it is listed (with its folio) when it blocks a change."""

    id: int
    folio: str
