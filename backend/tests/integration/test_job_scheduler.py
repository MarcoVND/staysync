"""TEC-10 against PostgreSQL: the single-instance lock, per-hotel isolation and the hold expiration task."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from backend.application.jobs import PerHotelJobRunner, SchedulerSupervisor
from backend.cli.scheduler import build_scheduled_jobs
from backend.domain.ports import JobScheduler
from backend.infrastructure.config import get_settings
from backend.infrastructure.database.advisory_lock import (
    SCHEDULER_ADVISORY_LOCK_KEY,
    PostgresAdvisoryLock,
)
from backend.infrastructure.database.email_queue import SqlAlchemyActiveHotelDirectory
from backend.infrastructure.database.tenant_context import hotel_transaction
from tests.integration.conftest import (
    APP_DATABASE_URL,
    CreateHotel,
    CreateLocation,
    Rooms,
)
from tests.unit.test_job_scheduler import FakeScheduler


async def scalar(session_factory: async_sessionmaker[AsyncSession], sql: str) -> object:
    async with session_factory() as session:
        return (await session.execute(text(sql))).scalar_one()


async def set_status(
    session_factory: async_sessionmaker[AsyncSession], hotel_id: int, status: str
) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE hotels SET status = CAST(:status AS hotel_status) WHERE id = :id"),
            {"status": status, "id": hotel_id},
        )


# --- Single instance (advisory lock) ---


@pytest.fixture
async def lock_engines(migrated_database: None) -> AsyncIterator[list[AsyncEngine]]:
    engines = [create_async_engine(APP_DATABASE_URL, poolclass=NullPool) for _ in range(2)]
    yield engines
    for engine in engines:
        await engine.dispose()


async def test_only_one_instance_gets_the_lock_and_the_other_takes_over_when_it_is_released(
    lock_engines: list[AsyncEngine],
):
    first, second = (PostgresAdvisoryLock(engine) for engine in lock_engines)

    assert await first.try_acquire() is True
    assert await second.try_acquire() is False
    assert await first.try_acquire() is True  # asking again does not stack another lock
    assert await first.is_held() is True and await second.is_held() is False

    await first.release()
    assert await first.is_held() is False
    assert await second.try_acquire() is True

    await second.release()


async def test_the_lock_is_freed_when_its_connection_dies(
    lock_engines: list[AsyncEngine], engine: AsyncEngine
):
    first, second = (PostgresAdvisoryLock(lock_engine) for lock_engine in lock_engines)
    assert await first.try_acquire() is True
    async with engine.begin() as connection:  # the schema owner may end other sessions
        await connection.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_locks "
                "WHERE locktype = 'advisory' AND objid = :low AND classid = :high"
            ),
            {
                "high": SCHEDULER_ADVISORY_LOCK_KEY >> 32,
                "low": SCHEDULER_ADVISORY_LOCK_KEY & 0xFFFFFFFF,
            },
        )

    assert await first.is_held() is False
    assert await second.try_acquire() is True
    await second.release()


async def test_of_two_schedulers_only_the_one_with_the_lock_runs_its_tasks(
    lock_engines: list[AsyncEngine],
):
    schedulers: list[JobScheduler] = [FakeScheduler(), FakeScheduler()]
    locks = [PostgresAdvisoryLock(lock_engine) for lock_engine in lock_engines]
    supervisors = [
        SchedulerSupervisor(lock, scheduler, check_interval_seconds=1)
        for lock, scheduler in zip(locks, schedulers, strict=True)
    ]

    assert [await supervisor.check_leadership() for supervisor in supervisors] == [True, False]
    assert [scheduler.events for scheduler in schedulers] == [["resume"], []]  # type: ignore[attr-defined]

    # The leader stops: its lock is freed and the waiting instance takes over on its next check.
    await locks[0].release()
    assert await supervisors[1].check_leadership() is True
    assert schedulers[1].events == ["resume"]  # type: ignore[attr-defined]
    await locks[1].release()


# --- Hotels that are processed ---


async def test_suspended_and_cancelled_hotels_are_not_listed(
    create_hotel: CreateHotel,
    session_factory: async_sessionmaker[AsyncSession],
    app_session_factory: async_sessionmaker[AsyncSession],
):
    active = await create_hotel("Activo", "activo")
    suspended = await create_hotel("Suspendido", "suspendido")
    cancelled = await create_hotel("Cancelado", "cancelado")
    trial = await create_hotel("Prueba", "prueba")
    await set_status(session_factory, active, "active")
    await set_status(session_factory, suspended, "suspended")
    await set_status(session_factory, cancelled, "cancelled")
    await set_status(session_factory, trial, "trial")

    listed = {
        hotel.id
        for hotel in await SqlAlchemyActiveHotelDirectory(app_session_factory).list_active()
    }

    assert listed == {active, trial}


async def test_each_hotel_is_processed_in_its_own_transaction_with_its_own_hotel_id(
    create_hotel: CreateHotel,
    create_location: CreateLocation,
    app_session_factory: async_sessionmaker[AsyncSession],
):
    first = await create_hotel("Uno", "uno")
    second = await create_hotel("Dos", "dos")
    await create_location("Sala Uno", hotel=first)
    await create_location("Sala Dos A", hotel=second)
    await create_location("Sala Dos B", hotel=second)

    async def probe(hotel_id: int) -> tuple[str, list[str]]:
        async with hotel_transaction(app_session_factory, hotel_id) as session:
            current = (
                await session.execute(text("SELECT current_setting('app.hotel_id')"))
            ).scalar_one()
            names = (
                (await session.execute(text("SELECT name FROM locations ORDER BY name")))
                .scalars()
                .all()
            )
            return current, list(names)

    report = await PerHotelJobRunner(SqlAlchemyActiveHotelDirectory(app_session_factory)).run(
        "probe", probe
    )

    assert report.results[first] == (str(first), ["Sala Uno"])
    assert report.results[second] == (str(second), ["Sala Dos A", "Sala Dos B"])
    assert report.failed_hotel_ids == ()


async def test_a_failing_hotel_rolls_back_alone_and_does_not_stop_the_others(
    create_hotel: CreateHotel,
    session_factory: async_sessionmaker[AsyncSession],
    app_session_factory: async_sessionmaker[AsyncSession],
):
    failing = await create_hotel("Falla", "falla")
    healthy = await create_hotel("Sano", "sano")

    async def add_location(hotel_id: int) -> int:
        async with hotel_transaction(app_session_factory, hotel_id) as session:
            await session.execute(
                text("INSERT INTO locations (name, address) VALUES ('Nueva', 'Calle 1')")
            )
            if hotel_id == failing:
                raise RuntimeError("boom")
            return hotel_id

    report = await PerHotelJobRunner(SqlAlchemyActiveHotelDirectory(app_session_factory)).run(
        "add_location", add_location
    )

    assert report.failed_hotel_ids == (failing,)
    assert report.results == {healthy: healthy}
    assert (
        await scalar(session_factory, f"SELECT count(*) FROM locations WHERE hotel_id = {failing}")
        == 0
    )
    assert (
        await scalar(session_factory, f"SELECT count(*) FROM locations WHERE hotel_id = {healthy}")
        == 1
    )


# --- The registered task ---


async def test_the_hold_expiration_task_is_idempotent_and_leaves_the_system_in_the_audit_log(
    hotel_id: int,
    rooms: Rooms,
    reserve: Callable[..., Awaitable[int]],
    session_factory: async_sessionmaker[AsyncSession],
    app_session_factory: async_sessionmaker[AsyncSession],
):
    reservation_id = await reserve(rooms.first, status="pending_deposit")
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE reservations SET hold_expires_at = now() - :ago * interval '1 second'"),
            {"ago": int(timedelta(hours=1).total_seconds())},
        )
    (job,) = build_scheduled_jobs(get_settings(), app_session_factory)

    assert job.interval_seconds == 300
    assert await job.run() == 1
    assert await job.run() == 0

    assert (
        await scalar(
            session_factory, f"SELECT status::text FROM reservations WHERE id = {reservation_id}"
        )
        == "cancelled"
    )
    async with session_factory() as session:
        audit_authors = (
            await session.execute(
                text(
                    "SELECT user_id, platform_user_id FROM audit_logs "
                    f"WHERE action = 'reservation_hold_expired' AND entity_id = {reservation_id}"
                )
            )
        ).all()
    assert [tuple(row) for row in audit_authors] == [(None, None)]
