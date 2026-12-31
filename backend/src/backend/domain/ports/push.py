from abc import ABC, abstractmethod
from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from enum import StrEnum

from backend.domain.push import NewPushSubscription, PushMessage, PushSubscription


class PushResult(StrEnum):
    SENT = "sent"
    GONE = "gone"
    """The push service no longer knows the subscription (404 or 410): delete it."""
    RETRY = "retry"
    """It may work in a moment: the service is busy or down, or the network failed."""
    FAILED = "failed"


class PushSubscriptionRepository(ABC):
    """The devices of the users of the hotel in the tenant context."""

    @abstractmethod
    async def save(self, subscription: NewPushSubscription) -> bool:
        """Add the device or, if the hotel already has its endpoint, give it to this user with the new keys.

        False means the endpoint belongs to another hotel: nothing was saved.
        """

    @abstractmethod
    async def delete(self, user_id: int, endpoint: str) -> None:
        """Forget a device of the user; nothing happens if it is not theirs or does not exist."""


class PushDeliveryRepository(ABC):
    """What sending a push reads and writes, outside the request that caused it."""

    @abstractmethod
    async def list_subscriptions(self, user_id: int) -> list[PushSubscription]:
        """The devices of the user; none if the user is not active."""

    @abstractmethod
    async def mark_sent(self, notification_id: int, sent_at: datetime) -> None:
        """Fill `staff_notifications.push_sent_at`."""

    @abstractmethod
    async def delete_subscriptions(self, subscription_ids: Sequence[int]) -> None: ...


class PushDeliveryScopeFactory(ABC):
    @abstractmethod
    def open(self, hotel_id: int) -> AbstractAsyncContextManager[PushDeliveryRepository]:
        """Begin a transaction for the hotel; commit on exit, roll back if the block raises."""


class PushSender(ABC):
    @abstractmethod
    async def send(self, subscription: PushSubscription, message: PushMessage) -> PushResult:
        """Hand the message to the push service of the browser. It never raises for a failed delivery."""
