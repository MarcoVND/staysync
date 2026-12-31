"""What the phone shows for a staff notice, and the screen it opens (TEC-09)."""

from dataclasses import dataclass

from backend.domain.cleaning import StaffNotification
from backend.domain.enums import StaffNotificationType

# Paths of the web app (`frontend/src/app/router.tsx`).
MY_TASKS_PATH = "/mis-tareas"
PENDING_TASKS_PATH = "/pendientes"
MAINTENANCE_PATH = "/mantenimiento"


@dataclass(frozen=True, slots=True)
class PushMessage:
    title: str
    body: str | None
    path: str
    """The screen the notification opens: always a path of the app, never a full URL."""
    tag: str
    """Notifications with the same tag replace each other on the phone."""


def push_message_for(notification: StaffNotification) -> PushMessage:
    return PushMessage(
        title=notification.title,
        body=notification.body,
        path=_path_for(notification),
        tag=f"staff-notification-{notification.id}",
    )


def _path_for(notification: StaffNotification) -> str:
    match notification.type:
        case StaffNotificationType.TASK_ASSIGNED:
            if notification.cleaning_task_id is None:
                return MY_TASKS_PATH
            return f"{MY_TASKS_PATH}/{notification.cleaning_task_id}"
        case StaffNotificationType.ROOM_DIRTY:
            return PENDING_TASKS_PATH
        case StaffNotificationType.MAINTENANCE_REPORTED:
            # The notice keeps the room, not the report: the list starts with what is not closed.
            return MAINTENANCE_PATH
