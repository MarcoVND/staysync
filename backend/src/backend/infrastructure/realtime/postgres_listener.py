import asyncio
import logging
from dataclasses import dataclass

import asyncpg
from sqlalchemy.engine import make_url

from backend.application.realtime import EventHub
from backend.domain.realtime import InvalidRealtimeMessageError, RealtimeMessage
from backend.infrastructure.realtime.postgres_publisher import REALTIME_CHANNEL

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ListenerTimings:
    """Seconds: first wait before reconnecting (doubles up to the max) and between health checks."""

    reconnect_initial_delay: float = 1.0
    reconnect_max_delay: float = 30.0
    health_check_interval: float = 30.0
    health_check_timeout: float = 10.0


def asyncpg_dsn(database_url: str) -> str:
    """`postgresql+asyncpg://...` (SQLAlchemy) as the plain URL asyncpg connects with."""
    return make_url(database_url).set(drivername="postgresql").render_as_string(hide_password=False)


class PostgresEventListener:
    """One dedicated connection per process with `LISTEN staysync_events`, feeding the hub.

    It never reads a table: it only listens, so it connects with the role of the hotels API
    (`staysync_app`), which needs no privilege for it. If the connection drops (or stops answering
    its periodic `SELECT 1`) the streams of this process end, because events may have been missed
    (the clients reconnect and refetch), and the listener reconnects with a growing wait.
    """

    def __init__(
        self, database_url: str, hub: EventHub, timings: ListenerTimings | None = None
    ) -> None:
        self._dsn = asyncpg_dsn(database_url)
        self._hub = hub
        self._timings = timings or ListenerTimings()
        self._task: asyncio.Task[None] | None = None
        self._listening = asyncio.Event()

    async def start(self) -> None:
        """Start listening in the background: an unreachable database never blocks the startup."""
        self._task = asyncio.create_task(self._run(), name="staysync-event-listener")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        self._task = None

    async def wait_until_listening(self, timeout: float = 10.0) -> None:
        await asyncio.wait_for(self._listening.wait(), timeout)

    async def _run(self) -> None:
        delay = self._timings.reconnect_initial_delay
        while True:
            try:
                await self._listen_until_lost()
                delay = self._timings.reconnect_initial_delay
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("the realtime listener lost its connection")
            self._listening.clear()
            self._hub.end_all_streams()
            await asyncio.sleep(delay)
            delay = min(delay * 2, self._timings.reconnect_max_delay)

    async def _listen_until_lost(self) -> None:
        connection = await asyncpg.connect(self._dsn)
        lost = asyncio.Event()
        connection.add_termination_listener(lambda _connection: lost.set())
        try:
            await connection.add_listener(REALTIME_CHANNEL, self._on_notification)
            self._listening.set()
            logger.info("listening to %s", REALTIME_CHANNEL)
            while not lost.is_set():
                try:
                    await asyncio.wait_for(lost.wait(), self._timings.health_check_interval)
                except TimeoutError:
                    await asyncio.wait_for(
                        connection.execute("SELECT 1"), self._timings.health_check_timeout
                    )
        finally:
            await self._close(connection)

    @staticmethod
    async def _close(connection: asyncpg.Connection) -> None:
        if connection.is_closed():
            return
        try:
            await asyncio.wait_for(connection.close(), timeout=5)
        except Exception:  # noqa: BLE001 - the connection is being discarded anyway
            connection.terminate()

    def _on_notification(
        self, _connection: asyncpg.Connection, _pid: int, _channel: str, payload: str
    ) -> None:
        try:
            message = RealtimeMessage.from_json(payload)
        except InvalidRealtimeMessageError:
            logger.warning("ignoring a malformed realtime payload")
            return
        self._hub.dispatch(message)
