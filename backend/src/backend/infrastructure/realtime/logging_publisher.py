import logging
from collections.abc import Sequence

from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent

logger = logging.getLogger(__name__)


class LoggingRealtimeEventPublisher(RealtimeEventPublisher):
    """Only writes the events to the log: for tests and for processes with no database transaction."""

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        for event in events:
            logger.info(
                "realtime event %s hotel=%s id=%s status=%s",
                event.name,
                event.hotel_id,
                event.entity_id,
                event.status,
            )
