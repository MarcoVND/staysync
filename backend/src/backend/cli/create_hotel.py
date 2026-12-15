import asyncio
from typing import Annotated

import typer

from backend.application.hotels import CreateHotel
from backend.domain.errors import HotelSlugAlreadyExistsError, InvalidHotelSlugError
from backend.domain.hotels import DEFAULT_HOTEL_TIMEZONE
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.audit import SqlAlchemyPlatformAuditLog
from backend.infrastructure.database.engine import command_session
from backend.infrastructure.database.repositories import SqlAlchemyHotelRepository

app = typer.Typer(
    add_completion=False, help="Da de alta un hotel con sus políticas y catálogo de cargos."
)


def _fail(message: str) -> typer.Exit:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


async def _create_hotel(name: str, slug: str, timezone: str) -> int:
    """Runs as the admin panel role (`staysync_platform`) through the function `provision_hotel()`."""
    async with command_session(get_settings().require_platform_database_url()) as session:
        use_case = CreateHotel(
            SqlAlchemyHotelRepository(session), SqlAlchemyPlatformAuditLog(session)
        )
        return await use_case.execute(name, slug, timezone)


@app.command()
def create_hotel(
    name: Annotated[str, typer.Option(help="Nombre comercial del hotel.")],
    slug: Annotated[str, typer.Option(help="Identificador en minúsculas, números y guiones.")],
    timezone: Annotated[str, typer.Option(help="Zona horaria del hotel.")] = DEFAULT_HOTEL_TIMEZONE,
) -> None:
    try:
        hotel_id = asyncio.run(_create_hotel(name, slug, timezone))
    except MissingSettingError as error:
        raise _fail(str(error)) from None
    except InvalidHotelSlugError:
        raise _fail(
            "El slug solo puede tener minúsculas, números y guiones (por ejemplo, real-del-gorrion)."
        ) from None
    except HotelSlugAlreadyExistsError:
        raise _fail("Ya existe un hotel con ese slug.") from None
    typer.echo(f"Hotel creado correctamente: {slug} (id {hotel_id})")
