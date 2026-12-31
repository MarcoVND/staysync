"""What the phone shows for a staff notice, and the screen it opens (TEC-09)."""

from dataclasses import dataclass

from backend.domain.cleaning import StaffNotification
from backend.domain.notifications import notification_path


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
        path=notification_path(
            notification.type, notification.cleaning_task_id, notification.maintenance_report_id
        ),
        tag=f"staff-notification-{notification.id}",
    )
