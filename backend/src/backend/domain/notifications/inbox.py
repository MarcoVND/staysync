"""What a user sees in «Notificaciones» (HU-46)."""

from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import StaffNotificationType
from backend.domain.notifications.paths import notification_path
from backend.domain.pagination import Page


@dataclass(frozen=True, slots=True)
class InboxNotification:
    id: int
    type: StaffNotificationType
    title: str
    body: str | None
    cleaning_task_id: int | None
    maintenance_report_id: int | None
    created_at: datetime
    read_at: datetime | None

    @property
    def path(self) -> str:
        return notification_path(self.type, self.cleaning_task_id, self.maintenance_report_id)


@dataclass(frozen=True, slots=True)
class NotificationInboxPage:
    page: Page[InboxNotification]
    unread_count: int
    """Of the whole inbox, not of the page: the number of the bell."""
