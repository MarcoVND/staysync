import asyncio
import contextlib
import logging

from backend.domain.ports import JobScheduler, LeadershipLock

logger = logging.getLogger(__name__)


class SchedulerSupervisor:
    """Keeps the tasks running in one process only (TEC-10).

    Every `check_interval_seconds` it asks the lock: the process that holds it resumes the scheduler;
    the others wait and try again, so one takes over when the leader dies. If the leader notices it
    lost the lock (its connection dropped) it pauses the scheduler until it gets the lock back.
    """

    def __init__(
        self, lock: LeadershipLock, scheduler: JobScheduler, check_interval_seconds: float
    ) -> None:
        self._lock = lock
        self._scheduler = scheduler
        self._check_interval_seconds = check_interval_seconds
        self._is_leader = False

    @property
    def is_leader(self) -> bool:
        return self._is_leader

    async def check_leadership(self) -> bool:
        """One check; True if this process is the leader afterwards."""
        if self._is_leader and not await self._lock.is_held():
            logger.warning("Scheduler lock lost: tasks paused until it is acquired again")
            self._scheduler.pause()
            self._is_leader = False
        if not self._is_leader and await self._lock.try_acquire():
            logger.info("Scheduler lock acquired: this instance runs the tasks")
            self._scheduler.resume()
            self._is_leader = True
        elif not self._is_leader:
            logger.info("Scheduler lock held by another instance: waiting, no task runs here")
        return self._is_leader

    async def run(self, stop: asyncio.Event) -> None:
        self._scheduler.start()
        try:
            while not stop.is_set():
                try:
                    await self.check_leadership()
                except Exception:
                    logger.exception("Scheduler leadership check failed")
                    self._scheduler.pause()
                    self._is_leader = False
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), timeout=self._check_interval_seconds)
        finally:
            self._scheduler.pause()
            self._is_leader = False
            await self._scheduler.shutdown()
            await self._lock.release()
