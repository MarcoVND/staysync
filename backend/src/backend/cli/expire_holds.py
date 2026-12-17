import asyncio
from typing import Annotated

import typer

from backend.application.reservations import ExpireHoldsOfActiveHotels
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.email_queue import SqlAlchemyActiveHotelDirectory
from backend.infrastructure.database.engine import create_app_session_factory
from backend.infrastructure.database.hotel_reservation_scopes import (
    SqlAlchemyHotelReservationScopeFactory,
)

app = typer.Typer(
    add_completion=False,
    help="Cancela las reservaciones cuyo apartado venció sin anticipo y libera sus habitaciones.",
)


async def _run(hotel_id: int | None) -> int:
    session_factory = create_app_session_factory(get_settings())
    expirer = ExpireHoldsOfActiveHotels(
        hotels=SqlAlchemyActiveHotelDirectory(session_factory),
        scopes=SqlAlchemyHotelReservationScopeFactory(session_factory),
        clock=SystemClock(),
    )
    if hotel_id is None:
        return await expirer.run_once()
    return await expirer.run_for_hotel(hotel_id)


@app.command()
def expire_holds(
    hotel_id: Annotated[
        int | None, typer.Option("--hotel-id", help="Solo este hotel; sin él, todos los activos.")
    ] = None,
) -> None:
    """Ejecuta una vez el vencimiento de apartados (TEC-10 lo programará cada 5 minutos)."""
    try:
        expired = asyncio.run(_run(hotel_id))
    except MissingSettingError as error:
        typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Reservaciones canceladas por apartado vencido: {expired}")
