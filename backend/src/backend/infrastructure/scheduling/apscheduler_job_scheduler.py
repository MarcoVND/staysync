import logging
from collections.abc import Sequence

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from backend.application.jobs import ScheduledJob
from backend.domain.ports import JobScheduler

logger = logging.getLogger(__name__)


class APSchedulerJobScheduler(JobScheduler):
    """APScheduler 3.x `AsyncIOScheduler` with the in-memory store (no persistence is needed).

    Each task: `max_instances=1` and `coalesce=True`, so a pass that takes longer than its interval
    never overlaps with the next one, and missed runs collapse into one. `misfire_grace_time` is the
    interval itself: a pass that was due while the scheduler was paused (not the leader) still runs
    once when it resumes.
    """

    def __init__(
        self, jobs: Sequence[ScheduledJob], scheduler: AsyncIOScheduler | None = None
    ) -> None:
        self._scheduler = scheduler or AsyncIOScheduler(timezone="UTC")
        for job in jobs:
            self._scheduler.add_job(
                _logged(job),
                IntervalTrigger(seconds=job.interval_seconds, timezone="UTC"),
                id=job.name,
                name=job.name,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=max(1, int(job.interval_seconds)),
                replace_existing=True,
            )

    def start(self) -> None:
        self._scheduler.start(paused=True)

    def resume(self) -> None:
        self._scheduler.resume()

    def pause(self) -> None:
        if self._scheduler.running:
            self._scheduler.pause()

    async def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=True)


def _logged(job: ScheduledJob):  # type: ignore[no-untyped-def]
    async def run() -> None:
        try:
            outcome = await job.run()
        except Exception:
            logger.exception("Scheduled task %s failed", job.name)
            return
        logger.info("Scheduled task %s finished: %s", job.name, outcome)

    return run
