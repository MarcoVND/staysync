from abc import ABC, abstractmethod
from datetime import datetime

from backend.domain.notifications import InboxNotification
from backend.domain.pagination import Page, PageRequest


class NotificationInbox(ABC):
    """The notices of ONE user (HU-46): every operation takes whose they are, and never touches the others."""

    @abstractmethod
    async def list_page(self, user_id: int, page_request: PageRequest) -> Page[InboxNotification]:
        """The latest first."""

    @abstractmethod
    async def count_unread(self, user_id: int) -> int: ...

    @abstractmethod
    async def mark_read(self, user_id: int, notification_id: int, read_at: datetime) -> bool:
        """False if the user has no such notice. One already read keeps its first `read_at`."""

    @abstractmethod
    async def mark_all_read(self, user_id: int, read_at: datetime) -> None: ...
