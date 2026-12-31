from backend.domain.errors import ResourceNotFoundError
from backend.domain.notifications import NotificationInboxPage
from backend.domain.pagination import PageRequest
from backend.domain.ports import Clock, NotificationInbox


class ListMyNotifications:
    """The notices of the user, the latest first, and how many they have not read (HU-46)."""

    def __init__(self, inbox: NotificationInbox) -> None:
        self._inbox = inbox

    async def execute(self, user_id: int, page_request: PageRequest) -> NotificationInboxPage:
        page = await self._inbox.list_page(user_id, page_request)
        return NotificationInboxPage(page, await self._inbox.count_unread(user_id))


class MarkNotificationRead:
    """Repeating it changes nothing. The notice of somebody else answers 404, like one that does not exist."""

    def __init__(self, inbox: NotificationInbox, clock: Clock) -> None:
        self._inbox = inbox
        self._clock = clock

    async def execute(self, user_id: int, notification_id: int) -> None:
        if not await self._inbox.mark_read(user_id, notification_id, self._clock.now()):
            raise ResourceNotFoundError("notification")


class MarkAllNotificationsRead:
    def __init__(self, inbox: NotificationInbox, clock: Clock) -> None:
        self._inbox = inbox
        self._clock = clock

    async def execute(self, user_id: int) -> None:
        await self._inbox.mark_all_read(user_id, self._clock.now())
