"""Events the screens of a hotel receive in real time (TEC-13).

An event only says WHAT happened to WHICH record: the screens ask the API for the rest, so no
entity travels in it. `location_ids` is the audience filter of the cleaning staff: they only
receive the events of their location.
"""

from dataclasses import dataclass, replace
from enum import StrEnum

from backend.domain.enums import (
    CleaningTaskStatus,
    MaintenanceStatus,
    ReservationStatus,
    RoomStatus,
)


class RealtimeEventName(StrEnum):
    RESERVATION_CHANGED = "reservation.changed"
    ROOM_STATUS_CHANGED = "room.status_changed"
    CLEANING_TASK_CHANGED = "cleaning_task.changed"
    MAINTENANCE_REPORT_CHANGED = "maintenance_report.changed"
    NOTIFICATION_CREATED = "notification.created"


@dataclass(frozen=True, slots=True)
class RealtimeEvent:
    """What happened to which record of which hotel.

    `entity_id` is the id of the record named by the event (reservation, room, cleaning task,
    maintenance report or notification). `room_id` is set when the event concerns a room and `location_ids` are the
    locations it concerns: when empty and there is a `room_id`, the publisher fills them from the room.
    With `user_id` the event is personal: only that user receives it, whatever the locations say.
    """

    name: RealtimeEventName
    hotel_id: int
    entity_id: int
    status: str | None = None
    room_id: int | None = None
    location_ids: tuple[int, ...] = ()
    user_id: int | None = None

    @classmethod
    def reservation_changed(
        cls, hotel_id: int, reservation_id: int, status: ReservationStatus | None = None
    ) -> RealtimeEvent:
        """A reservation was created or changed; `status` is the new one when the caller knows it."""
        return cls(
            RealtimeEventName.RESERVATION_CHANGED,
            hotel_id,
            reservation_id,
            status.value if status else None,
        )

    @classmethod
    def room_status_changed(
        cls, hotel_id: int, room_id: int, status: RoomStatus, location_ids: tuple[int, ...] = ()
    ) -> RealtimeEvent:
        return cls(
            RealtimeEventName.ROOM_STATUS_CHANGED,
            hotel_id,
            room_id,
            status.value,
            room_id=room_id,
            location_ids=location_ids,
        )

    @classmethod
    def cleaning_task_changed(
        cls,
        hotel_id: int,
        task_id: int,
        room_id: int,
        status: CleaningTaskStatus,
        location_ids: tuple[int, ...] = (),
    ) -> RealtimeEvent:
        """A cleaning task was opened or changed; `status` is the task's (`pending` when new)."""
        return cls(
            RealtimeEventName.CLEANING_TASK_CHANGED,
            hotel_id,
            task_id,
            status.value,
            room_id=room_id,
            location_ids=location_ids,
        )

    @classmethod
    def maintenance_report_changed(
        cls,
        hotel_id: int,
        report_id: int,
        room_id: int,
        status: MaintenanceStatus,
        location_ids: tuple[int, ...] = (),
    ) -> RealtimeEvent:
        """A failure was reported, or its report moved on; `status` is the report's (HU-28)."""
        return cls(
            RealtimeEventName.MAINTENANCE_REPORT_CHANGED,
            hotel_id,
            report_id,
            status.value,
            room_id=room_id,
            location_ids=location_ids,
        )

    @classmethod
    def notification_created(
        cls, hotel_id: int, notification_id: int, user_id: int
    ) -> RealtimeEvent:
        """A user has a new notice (HU-46); nobody else hears about it."""
        return cls(
            RealtimeEventName.NOTIFICATION_CREATED,
            hotel_id,
            notification_id,
            user_id=user_id,
        )

    def with_location_ids(self, location_ids: tuple[int, ...]) -> RealtimeEvent:
        return replace(self, location_ids=location_ids)
