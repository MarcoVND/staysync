"""The wire side of the event channel: server-sent events over a plain streaming response."""

import asyncio
from collections.abc import AsyncIterator

from backend.application.realtime import EventHub
from backend.domain.realtime import RealtimeAudience, RealtimeMessage

HEARTBEAT_COMMENT = ": ping\n\n"
CONNECTED_COMMENT = ": connected\n\n"


def format_server_sent_event(message: RealtimeMessage) -> str:
    """`id`, `event` and `data` (one line of JSON, the object that went through NOTIFY, without the recipient)."""
    return (
        f"id: {message.id}\nevent: {message.name.value}\ndata: {message.for_client().to_json()}\n\n"
    )


async def stream_events(
    hub: EventHub,
    audience: RealtimeAudience,
    heartbeat_interval: float,
    max_duration: float,
) -> AsyncIterator[str]:
    """Events of the audience until the stream must end.

    It ends after `max_duration` seconds (the life of the access token: the client reconnects with
    a fresh one, so a revoked or expired session cannot keep listening) or when the hub says so.
    While nothing happens it sends `: ping` every `heartbeat_interval` seconds.
    Leaving the generator (the client disconnected) removes the subscription.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max_duration
    with hub.subscribe(audience) as subscription:
        yield CONNECTED_COMMENT
        while (remaining := deadline - loop.time()) > 0:
            try:
                message = await asyncio.wait_for(
                    subscription.queue.get(), timeout=min(heartbeat_interval, remaining)
                )
            except TimeoutError:
                if deadline - loop.time() > 0:
                    yield HEARTBEAT_COMMENT
                continue
            if message is None:
                return
            yield format_server_sent_event(message)
