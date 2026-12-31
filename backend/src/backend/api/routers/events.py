from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from backend.api.access_control import require_authenticated_role
from backend.api.dependencies import get_access_claims, get_clock, get_current_user, get_event_hub
from backend.api.event_stream import stream_events
from backend.application.realtime import EventHub
from backend.domain.ports import Clock
from backend.domain.realtime import RealtimeAudience
from backend.domain.tokens import TokenClaims
from backend.domain.users import User
from backend.infrastructure.config import Settings, get_settings

# Every role listens (`require_authenticated_role`): what each one receives is decided by its
# audience (hotel, recipient and, for the cleaning staff, location), not by a module.
router = APIRouter(tags=["realtime"], dependencies=[Depends(require_authenticated_role())])


@router.get("/eventos", response_class=StreamingResponse)
async def stream_hotel_events(
    user: Annotated[User, Depends(get_current_user)],
    claims: Annotated[TokenClaims, Depends(get_access_claims)],
    hub: Annotated[EventHub, Depends(get_event_hub)],
    clock: Annotated[Clock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StreamingResponse:
    """Server-sent events of the user's hotel: `reservation.changed`, `room.status_changed`,
    `cleaning_task.changed`, `maintenance_report.changed` and `notification.created` (only to its
    recipient). The cleaning staff only gets those of its location.

    Needs the `Authorization: Bearer` header, so the browser reads it with `fetch`, not `EventSource`.
    Each event has `id`, `event` and a JSON `data` with `type`, `hotel_id`, `location_ids`, `entity_id`
    and `data`; the screen asks the API for the rest. A `: ping` comment goes out every 25 s. The stream
    ends when the access token expires: the client reconnects with the refreshed one.
    """
    max_duration = max((claims.expires_at - clock.now()).total_seconds(), 0.0)
    return StreamingResponse(
        stream_events(
            hub,
            RealtimeAudience.for_user(user),
            settings.realtime_heartbeat_interval_seconds,
            max_duration,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
