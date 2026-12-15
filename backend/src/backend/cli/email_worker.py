import asyncio
import logging
import signal
from typing import Annotated

import typer

from backend.application.emails import EmailWorker
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.engine import create_app_session_factory
from backend.infrastructure.email.factory import build_email_dispatcher

app = typer.Typer(add_completion=False, help="Envía los correos pendientes de cada hotel.")

logger = logging.getLogger(__name__)


async def _run(once: bool) -> None:
    settings = get_settings()
    dispatcher = build_email_dispatcher(settings, create_app_session_factory(settings))
    if once:
        summary = await dispatcher.run_once()
        typer.echo(
            f"Enviados: {summary.sent}, reintentos: {summary.retried}, fallidos: {summary.failed}, "
            f"hoteles con error: {summary.hotels_with_errors}"
        )
        return

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for stop_signal in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(stop_signal, stop.set)
    logger.info("Email worker started (every %s seconds)", settings.email_worker_interval_seconds)
    await EmailWorker(dispatcher.run_once, settings.email_worker_interval_seconds).run(stop)
    logger.info("Email worker stopped")


@app.command()
def email_worker(
    once: Annotated[
        bool, typer.Option("--once", help="Hace una sola pasada y termina (pruebas o cron).")
    ] = False,
) -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    try:
        asyncio.run(_run(once))
    except MissingSettingError as error:
        typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None
