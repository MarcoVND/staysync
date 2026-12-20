import uuid
from collections.abc import Sequence

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent, RealtimeMessage
from backend.infrastructure.database.models import RoomModel

# One channel for every hotel: the payload names the hotel and each API process filters.
REALTIME_CHANNEL = "staysync_events"


class PostgresRealtimeEventPublisher(RealtimeEventPublisher):
    """`pg_notify` inside the transaction of the request.

    NOTIFY is queued by PostgreSQL and delivered only when the transaction COMMITS (a rollback drops
    it), so a screen never hears about a change that did not happen, and a change is never silent:
    there is no window between the commit and a second connection. Every API process listening to
    the channel receives it, which is what makes several processes work.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def publish(self, events: Sequence[RealtimeEvent]) -> None:
        for event in await self._with_locations(events):
            message = RealtimeMessage.from_event(event, uuid.uuid4().hex)
            await self._session.execute(
                text("SELECT pg_notify(:channel, :payload)"),
                {"channel": REALTIME_CHANNEL, "payload": message.to_json()},
            )

    async def _with_locations(self, events: Sequence[RealtimeEvent]) -> list[RealtimeEvent]:
        """Events of a room name the room's location: the audience filter of the cleaning staff."""
        room_ids = {
            event.room_id
            for event in events
            if event.room_id is not None and not event.location_ids
        }
        locations: dict[int, int] = {}
        if room_ids:
            rows = await self._session.execute(
                select(RoomModel.id, RoomModel.location_id).where(RoomModel.id.in_(room_ids))
            )
            locations = {room_id: location_id for room_id, location_id in rows.all()}
        return [
            event.with_location_ids((locations[event.room_id],))
            if event.room_id in locations and not event.location_ids
            else event
            for event in events
        ]
