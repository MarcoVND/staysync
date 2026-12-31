import asyncio
import logging

from backend.domain.cleaning import StaffNotification
from backend.domain.ports import Clock, PushDeliveryScopeFactory, PushResult, PushSender
from backend.domain.push import PushMessage, PushSubscription, push_message_for

logger = logging.getLogger(__name__)

RETRY_DELAY_SECONDS = 5.0


class DeliverPush:
    """Sends a saved notice to every device of its recipient, after the operation was committed.

    No transaction is open while it talks to the push services. It never raises: the notice is already in
    the app, and an empty `push_sent_at` tells that no device got it.
    """

    def __init__(
        self,
        scopes: PushDeliveryScopeFactory,
        sender: PushSender,
        clock: Clock,
        retry_delay_seconds: float = RETRY_DELAY_SECONDS,
    ) -> None:
        self._scopes = scopes
        self._sender = sender
        self._clock = clock
        self._retry_delay_seconds = retry_delay_seconds

    async def execute(self, hotel_id: int, notification: StaffNotification) -> None:
        try:
            await self._deliver(hotel_id, notification)
        except Exception:
            logger.exception("Push of notification %s (hotel %s) failed", notification.id, hotel_id)

    async def _deliver(self, hotel_id: int, notification: StaffNotification) -> None:
        async with self._scopes.open(hotel_id) as repository:
            subscriptions = await repository.list_subscriptions(notification.user_id)
        if not subscriptions:
            return
        message = push_message_for(notification)
        results = await asyncio.gather(
            *(self._send(subscription, message) for subscription in subscriptions)
        )
        gone = [
            subscription.id
            for subscription, result in zip(subscriptions, results, strict=True)
            if result is PushResult.GONE
        ]
        sent = PushResult.SENT in results
        if not sent and not gone:
            return
        async with self._scopes.open(hotel_id) as repository:
            if sent:
                await repository.mark_sent(notification.id, self._clock.now())
            if gone:
                await repository.delete_subscriptions(gone)

    async def _send(self, subscription: PushSubscription, message: PushMessage) -> PushResult:
        """One device; a failure that may pass is tried once more. One device never stops the others."""
        try:
            result = await self._sender.send(subscription, message)
            if result is PushResult.RETRY:
                await asyncio.sleep(self._retry_delay_seconds)
                result = await self._sender.send(subscription, message)
        except Exception:
            logger.exception("Unexpected error sending a push to subscription %s", subscription.id)
            return PushResult.FAILED
        return result
