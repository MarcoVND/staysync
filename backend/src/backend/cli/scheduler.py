import asyncio
import logging
import signal

import typer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.application.jobs import ScheduledJob, SchedulerSupervisor
from backend.application.reservations import ExpireHoldsOfActiveHotels
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import MissingSettingError, Settings, get_settings
from backend.infrastructure.database.advisory_lock import PostgresAdvisoryLock
from backend.infrastructure.database.email_queue import SqlAlchemyActiveHotelDirectory
from backend.infrastructure.database.engine import create_engine, create_session_factory
from backend.infrastructure.database.hotel_reservation_scopes import (
    SqlAlchemyHotelReservationScopeFactory,
)
from backend.infrastructure.scheduling.apscheduler_job_scheduler import APSchedulerJobScheduler

app = typer.Typer(
    add_completion=False,
    help="Ejecuta las tareas programadas de cada hotel desde una sola instancia activa.",
)

logger = logging.getLogger(__name__)


def build_scheduled_jobs(
    settings: Settings, session_factory: async_sessionmaker[AsyncSession]
) -> list[ScheduledJob]:
    """The tasks of the system. A new one is a new `ScheduledJob` here, built on `PerHotelJobRunner`."""
    hold_expiration = ExpireHoldsOfActiveHotels(
        hotels=SqlAlchemyActiveHotelDirectory(session_factory),
        scopes=SqlAlchemyHotelReservationScopeFactory(session_factory),
        clock=SystemClock(),
    )
    return [
        ScheduledJob(
            name=ExpireHoldsOfActiveHotels.TASK_NAME,
            interval_seconds=settings.scheduler_hold_expiration_interval_seconds,
            run=hold_expiration.run_once,
        )
    ]


async def _run() -> None:
    settings = get_settings()
    # The pool serves the tasks; the lock has its own engine so its connection is never shared.
    tasks_engine = create_engine(settings.database_url)
    lock_engine = create_engine(settings.database_url)
    supervisor = SchedulerSupervisor(
        lock=PostgresAdvisoryLock(lock_engine),
        scheduler=APSchedulerJobScheduler(
            build_scheduled_jobs(settings, create_session_factory(tasks_engine))
        ),
        check_interval_seconds=settings.scheduler_leadership_check_interval_seconds,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for stop_signal in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(stop_signal, stop.set)
    logger.info("Scheduler started")
    try:
        await supervisor.run(stop)
    finally:
        await tasks_engine.dispose()
        await lock_engine.dispose()
    logger.info("Scheduler stopped")


@app.command()
def scheduler() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        asyncio.run(_run())
    except MissingSettingError as error:
        typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None
