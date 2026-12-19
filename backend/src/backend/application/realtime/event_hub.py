import asyncio
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from backend.domain.realtime import RealtimeAudience, RealtimeMessage

logger = logging.getLogger(__name__)

# A screen that does not read for this many events loses the oldest ones (it refetches anyway).
SUBSCRIBER_QUEUE_SIZE = 256


class EventSubscription:
    """One open connection: its audience and the queue its stream reads.

    `None` in the queue means «end the stream» (the client reconnects and refetches).
    """

    def __init__(self, audience: RealtimeAudience) -> None:
        self.audience = audience
        self.queue: asyncio.Queue[RealtimeMessage | None] = asyncio.Queue(SUBSCRIBER_QUEUE_SIZE)

    def offer(self, message: RealtimeMessage | None) -> None:
        if self.queue.full():
            self.queue.get_nowait()
        self.queue.put_nowait(message)


class EventHub:
    """The in-memory subscribers of THIS process; the listener of the process feeds it."""

    def __init__(self) -> None:
        self._subscriptions: set[EventSubscription] = set()

    @property
    def subscriber_count(self) -> int:
        return len(self._subscriptions)

    @contextmanager
    def subscribe(self, audience: RealtimeAudience) -> Iterator[EventSubscription]:
        subscription = EventSubscription(audience)
        self._subscriptions.add(subscription)
        try:
            yield subscription
        finally:
            self._subscriptions.discard(subscription)

    def dispatch(self, message: RealtimeMessage) -> int:
        """Hand the message to every subscriber whose audience accepts it; returns how many."""
        delivered = 0
        for subscription in tuple(self._subscriptions):
            if subscription.audience.accepts(message):
                subscription.offer(message)
                delivered += 1
        return delivered

    def end_all_streams(self) -> None:
        """The listener lost its connection: events may have been missed, so every client reconnects."""
        logger.warning(
            "ending %d event streams after losing the listener", len(self._subscriptions)
        )
        for subscription in tuple(self._subscriptions):
            subscription.offer(None)
