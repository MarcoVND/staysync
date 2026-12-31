from datetime import datetime

from pydantic import BaseModel

from backend.domain.enums import StaffNotificationType
from backend.domain.notifications import InboxNotification, NotificationInboxPage


class NotificationResponse(BaseModel):
    id: int
    type: StaffNotificationType
    title: str
    body: str | None
    path: str
    """The screen of the web app it opens, the same as its push."""
    created_at: datetime
    read_at: datetime | None

    @classmethod
    def from_notification(cls, notification: InboxNotification) -> NotificationResponse:
        return cls(
            id=notification.id,
            type=notification.type,
            title=notification.title,
            body=notification.body,
            path=notification.path,
            created_at=notification.created_at,
            read_at=notification.read_at,
        )


class NotificationPageResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    page: int
    page_size: int
    unread_count: int
    """Of all the notices of the user, not only of this page."""

    @classmethod
    def from_inbox(cls, inbox: NotificationInboxPage) -> NotificationPageResponse:
        return cls(
            items=[NotificationResponse.from_notification(item) for item in inbox.page.items],
            total=inbox.page.total,
            page=inbox.page.page,
            page_size=inbox.page.page_size,
            unread_count=inbox.unread_count,
        )
