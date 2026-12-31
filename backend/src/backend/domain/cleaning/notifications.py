"""The notice the employee gets when a task is assigned to them (RF-47)."""

from dataclasses import dataclass

from backend.domain.enums import StaffNotificationType

TASK_ASSIGNED_TITLE = "Tarea asignada"
ROOM_DIRTY_TITLE = "Habitación sucia"


@dataclass(frozen=True, slots=True)
class NewStaffNotification:
    user_id: int
    type: StaffNotificationType
    title: str
    body: str | None = None
    room_id: int | None = None
    cleaning_task_id: int | None = None
    maintenance_report_id: int | None = None


@dataclass(frozen=True, slots=True)
class StaffNotification:
    """A saved in-app notice: what the push channel (TEC-09) needs to deliver it."""

    id: int
    user_id: int
    type: StaffNotificationType
    title: str
    body: str | None
    room_id: int | None
    cleaning_task_id: int | None
    maintenance_report_id: int | None = None


def task_assigned_notification(
    user_id: int, task_id: int, room_id: int, room_code: str, location_name: str
) -> NewStaffNotification:
    return NewStaffNotification(
        user_id=user_id,
        type=StaffNotificationType.TASK_ASSIGNED,
        title=TASK_ASSIGNED_TITLE,
        body=f"Limpiar la habitación {room_code} · {location_name}",
        room_id=room_id,
        cleaning_task_id=task_id,
    )


def room_dirty_notification(
    user_id: int, task_id: int, room_id: int, room_code: str, location_name: str
) -> NewStaffNotification:
    """The notice «Habitación sucia» the housekeeping staff of the room's location gets (HU-26)."""
    return NewStaffNotification(
        user_id=user_id,
        type=StaffNotificationType.ROOM_DIRTY,
        title=ROOM_DIRTY_TITLE,
        body=f"La habitación {room_code} · {location_name} espera limpieza",
        room_id=room_id,
        cleaning_task_id=task_id,
    )
