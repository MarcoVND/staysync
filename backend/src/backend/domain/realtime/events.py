"""Events the screens of a hotel receive in real time (TEC-13 wires the transport)."""

from dataclasses import dataclass
from enum import StrEnum

from backend.domain.enums import ReservationStatus, RoomStatus


class RealtimeEventName(StrEnum):
    RESERVATION_CHANGED = "reservation.changed"
    ROOM_STATUS_CHANGED = "room.status_changed"


@dataclass(frozen=True, slots=True)
class RealtimeEvent:
    """What happened to which record of which hotel; the screens read the rest from the API."""

    name: RealtimeEventName
    hotel_id: int
    entity_id: int
    status: str

    @classmethod
    def reservation_changed(
        cls, hotel_id: int, reservation_id: int, status: ReservationStatus
    ) -> RealtimeEvent:
        return cls(RealtimeEventName.RESERVATION_CHANGED, hotel_id, reservation_id, status.value)

    @classmethod
    def room_status_changed(cls, hotel_id: int, room_id: int, status: RoomStatus) -> RealtimeEvent:
        return cls(RealtimeEventName.ROOM_STATUS_CHANGED, hotel_id, room_id, status.value)
