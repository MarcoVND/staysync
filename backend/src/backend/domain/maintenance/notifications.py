"""The notice the managers get when a failure is reported (RF-47)."""

from backend.domain.cleaning import NewStaffNotification
from backend.domain.enums import StaffNotificationType
from backend.domain.maintenance.reports import MaintenanceRoom

MAINTENANCE_REPORTED_TITLE = "Falla reportada"
MAX_BODY_LENGTH = 255  # column `staff_notifications.body`


def maintenance_reported_notification(
    user_id: int, report_id: int, room: MaintenanceRoom, description: str, blocks_room: bool
) -> NewStaffNotification:
    blocked = " (fuera de servicio)" if blocks_room else ""
    body = f"Habitación {room.code} · {room.location_name}{blocked}: {description}"
    if len(body) > MAX_BODY_LENGTH:
        body = f"{body[: MAX_BODY_LENGTH - 1]}…"
    return NewStaffNotification(
        user_id=user_id,
        type=StaffNotificationType.MAINTENANCE_REPORTED,
        title=MAINTENANCE_REPORTED_TITLE,
        body=body,
        room_id=room.id,
        maintenance_report_id=report_id,
    )
