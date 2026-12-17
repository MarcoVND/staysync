"""TEC-10: the per-hotel runner, the single-instance supervisor and the APScheduler registration."""

import asyncio
import logging

import pytest
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from backend.application.jobs import PerHotelJobRunner, ScheduledJob, SchedulerSupervisor
from backend.domain.hotels import ActiveHotel
from backend.domain.ports import ActiveHotelDirectory, JobScheduler, LeadershipLock
from backend.infrastructure.scheduling.apscheduler_job_scheduler import APSchedulerJobScheduler


class Hotels(ActiveHotelDirectory):
    def __init__(self, *ids: int) -> None:
        self._ids = ids

    async def list_active(self) -> list[ActiveHotel]:
        return [ActiveHotel(hotel_id, "America/Mexico_City") for hotel_id in self._ids]


async def test_the_runner_continues_after_a_failing_hotel_and_reports_it(
    caplog: pytest.LogCaptureFixture,
):
    visited: list[int] = []

    async def task(hotel_id: int) -> str:
        visited.append(hotel_id)
        if hotel_id == 2:
            raise RuntimeError("boom")
        return f"done-{hotel_id}"

    with caplog.at_level(logging.ERROR):
        report = await PerHotelJobRunner(Hotels(1, 2, 3)).run("demo", task)

    assert visited == [1, 2, 3]
    assert report.results == {1: "done-1", 3: "done-3"}
    assert report.failed_hotel_ids == (2,)
    assert "demo failed for hotel 2" in caplog.text


async def test_the_runner_without_hotels_does_nothing():
    report = await PerHotelJobRunner(Hotels()).run("demo", lambda hotel_id: asyncio.sleep(0))
    assert report.results == {}
    assert report.failed_hotel_ids == ()


class FakeLock(LeadershipLock):
    def __init__(self, available: bool = True) -> None:
        self.available = available
        self.held = False
        self.released = 0

    async def try_acquire(self) -> bool:
        if self.held:
            return True
        self.held = self.available
        return self.held

    async def is_held(self) -> bool:
        return self.held

    async def release(self) -> None:
        self.held = False
        self.released += 1


class FakeScheduler(JobScheduler):
    def __init__(self) -> None:
        self.events: list[str] = []

    def start(self) -> None:
        self.events.append("start")

    def resume(self) -> None:
        self.events.append("resume")

    def pause(self) -> None:
        self.events.append("pause")

    async def shutdown(self) -> None:
        self.events.append("shutdown")


async def test_without_the_lock_no_task_runs():
    lock, scheduler = FakeLock(available=False), FakeScheduler()
    supervisor = SchedulerSupervisor(lock, scheduler, check_interval_seconds=1)

    assert await supervisor.check_leadership() is False
    assert await supervisor.check_leadership() is False
    assert "resume" not in scheduler.events


async def test_it_takes_over_when_the_lock_becomes_available_and_resumes_once():
    lock, scheduler = FakeLock(available=False), FakeScheduler()
    supervisor = SchedulerSupervisor(lock, scheduler, check_interval_seconds=1)
    await supervisor.check_leadership()

    lock.available = True

    assert await supervisor.check_leadership() is True
    assert await supervisor.check_leadership() is True
    assert scheduler.events == ["resume"]


async def test_losing_the_lock_pauses_the_tasks_until_it_is_acquired_again():
    lock, scheduler = FakeLock(), FakeScheduler()
    supervisor = SchedulerSupervisor(lock, scheduler, check_interval_seconds=1)
    await supervisor.check_leadership()

    lock.held, lock.available = False, False
    assert await supervisor.check_leadership() is False
    lock.available = True
    assert await supervisor.check_leadership() is True

    assert scheduler.events == ["resume", "pause", "resume"]


async def test_stopping_pauses_shuts_down_and_releases_the_lock():
    lock, scheduler = FakeLock(), FakeScheduler()
    supervisor = SchedulerSupervisor(lock, scheduler, check_interval_seconds=60)
    stop = asyncio.Event()

    running = asyncio.create_task(supervisor.run(stop))
    await asyncio.sleep(0.05)
    assert supervisor.is_leader
    stop.set()
    await asyncio.wait_for(running, timeout=5)

    assert scheduler.events == ["start", "resume", "pause", "shutdown"]
    assert lock.released == 1
    assert not supervisor.is_leader


async def test_the_job_is_registered_with_its_interval_and_no_overlap():
    async def run() -> int:
        return 0

    inner = AsyncIOScheduler(timezone="UTC")
    APSchedulerJobScheduler([ScheduledJob("hold_expiration", 300, run)], inner)

    (job,) = inner.get_jobs()
    assert job.id == "hold_expiration"
    assert job.trigger.interval.total_seconds() == 300
    assert job.max_instances == 1
    assert job.coalesce is True
    assert job.misfire_grace_time == 300


async def test_a_paused_scheduler_runs_nothing_and_a_failing_task_does_not_break_it():
    calls: list[str] = []

    async def failing() -> int:
        calls.append("ran")
        raise RuntimeError("boom")

    scheduler = APSchedulerJobScheduler([ScheduledJob("failing", 0.05, failing)])
    scheduler.start()
    await asyncio.sleep(0.2)
    assert calls == []

    scheduler.resume()
    await asyncio.sleep(0.3)
    scheduler.pause()
    await scheduler.shutdown()

    assert len(calls) >= 1
