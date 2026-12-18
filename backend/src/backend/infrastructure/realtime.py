import logging
from collections.abc import Sequence

from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent

logger = logging.getLogger(__name__)


class LoggingRealtimeEventPublisher(RealtimeEventPublisher):
    """Stand-in until TEC-13 brings the transport: the events are only written to the log."""

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        for event in events:
            logger.info(
                "realtime event %s hotel=%s id=%s status=%s",
                event.name,
                event.hotel_id,
                event.entity_id,
                event.status,
            )
