import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from backend.application.push import DeliverPush
from backend.domain.cleaning import StaffNotification
from backend.domain.ports import PushNotifier

logger = logging.getLogger(__name__)

MAX_CONCURRENT_DELIVERIES = 10
SHUTDOWN_TIMEOUT_SECONDS = 5.0


class BackgroundTasks:
    """Work that goes on after the response, a few at a time. The API waits a moment for it when it stops."""

    def __init__(self, max_concurrent: int = MAX_CONCURRENT_DELIVERIES) -> None:
        self._slots = asyncio.Semaphore(max_concurrent)
        # The event loop only keeps weak references to the tasks.
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.get_running_loop().create_task(self._run(work))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(self, work: Coroutine[Any, Any, None]) -> None:
        try:
            async with self._slots:
                await work
        finally:
            work.close()  # does nothing unless it was cancelled while waiting for its turn

    async def wait(self) -> None:
        while self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def close(self, timeout_seconds: float = SHUTDOWN_TIMEOUT_SECONDS) -> None:
        """Wait for what is on its way; cancel what takes longer than the timeout."""
        if not self._tasks:
            return
        _done, pending = await asyncio.wait(self._tasks, timeout=timeout_seconds)
        for task in pending:
            task.cancel()
        if pending:
            logger.warning("%s pushes were not sent: the API is stopping", len(pending))
            await asyncio.gather(*pending, return_exceptions=True)


class BackgroundPushNotifier(PushNotifier):
    """Keeps the notices of the request and sends them once its transaction commits; a rollback sends nothing."""

    def __init__(
        self, session: AsyncSession, hotel_id: int, deliver: DeliverPush, tasks: BackgroundTasks
    ) -> None:
        self._hotel_id = hotel_id
        self._deliver = deliver
        self._tasks = tasks
        self._pending: list[StaffNotification] = []
        # The session only lives for this request, so the listener goes away with it.
        event.listen(session.sync_session, "after_commit", self._after_commit)

    async def send(self, notification: StaffNotification) -> None:
        self._pending.append(notification)

    def _after_commit(self, session: Session) -> None:
        # Releasing a savepoint also fires this event, and the outer transaction may still roll back.
        if session.in_nested_transaction():
            return
        pending, self._pending = self._pending, []
        for notification in pending:
            self._tasks.start(self._deliver.execute(self._hotel_id, notification))
