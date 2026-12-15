import asyncio
from typing import Annotated

import typer

from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.dev_seed import DEV_PASSWORD, DevAccount, seed_development_data
from backend.infrastructure.database.engine import command_session
from backend.infrastructure.security import PwdlibPasswordHasher

app = typer.Typer(
    add_completion=False, help="Carga datos de desarrollo (dos hoteles, usuarios y un super admin)."
)


async def _seed() -> list[DevAccount]:
    # Needs the schema owner: the admin panel role cannot create locations.
    async with command_session(get_settings().require_migrations_database_url()) as session:
        return await seed_development_data(session, PwdlibPasswordHasher())


@app.command()
def seed_dev(
    yes: Annotated[
        bool, typer.Option("--yes", help="Confirma que la base de datos es de desarrollo.")
    ] = False,
) -> None:
    if not yes:
        typer.secho(
            "Error: este comando carga datos de prueba con una contraseña conocida; "
            "nunca lo ejecutes en producción. Repite el comando con --yes para confirmar.",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)
    try:
        accounts = asyncio.run(_seed())
    except MissingSettingError as error:
        typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None

    typer.echo("Datos de desarrollo listos. Cuentas:")
    for account in accounts:
        typer.echo(f"  {account.email}  ({account.role}, {account.scope})")
    typer.echo(f"Contraseña de desarrollo para las cuentas nuevas: {DEV_PASSWORD}")
