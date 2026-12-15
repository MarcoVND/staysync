import asyncio
import getpass
import os
from typing import Annotated

import typer

from backend.application.auth import CreateInitialManager
from backend.application.auth.create_initial_manager import MIN_PASSWORD_LENGTH
from backend.application.hotels import CreateManagerForHotel
from backend.domain.errors import EmailAlreadyRegisteredError, HotelNotFoundError, WeakPasswordError
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.audit import SqlAlchemyAuditLog
from backend.infrastructure.database.engine import command_session
from backend.infrastructure.database.repositories import (
    SqlAlchemyHotelRepository,
    SqlAlchemyUserRepository,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.security import PwdlibPasswordHasher

PASSWORD_ENV_VARIABLE = "STAYSYNC_MANAGER_PASSWORD"

app = typer.Typer(add_completion=False, help="Crea el gerente inicial de un hotel.")


def _fail(message: str) -> typer.Exit:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


def _read_password() -> str:
    password = os.environ.get(PASSWORD_ENV_VARIABLE)
    if password is not None:
        return password
    password = getpass.getpass("Contraseña: ")
    if getpass.getpass("Confirma la contraseña: ") != password:
        raise _fail("Las contraseñas no coinciden.")
    return password


async def _create_manager(hotel_slug: str, full_name: str, email: str, password: str) -> None:
    """Runs as the admin panel role (`staysync_platform`), the only one allowed to invite a manager."""
    async with command_session(get_settings().require_platform_database_url()) as session:
        tenant_context = PostgresTenantContext(session)
        use_case = CreateManagerForHotel(
            SqlAlchemyHotelRepository(session),
            tenant_context,
            CreateInitialManager(SqlAlchemyUserRepository(session), PwdlibPasswordHasher()),
            SqlAlchemyAuditLog(session),
        )
        await use_case.execute(hotel_slug, full_name, email, password)


@app.command()
def create_manager(
    hotel: Annotated[str, typer.Option(help="Slug del hotel al que pertenece el gerente.")],
    name: Annotated[str, typer.Option(help="Nombre completo del gerente.")],
    email: Annotated[str, typer.Option(help="Correo con el que iniciará sesión.")],
) -> None:
    password = _read_password()
    try:
        asyncio.run(_create_manager(hotel, name, email, password))
    except MissingSettingError as error:
        raise _fail(str(error)) from None
    except HotelNotFoundError:
        raise _fail(f"No existe un hotel con el slug «{hotel}».") from None
    except WeakPasswordError:
        raise _fail(
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres."
        ) from None
    except EmailAlreadyRegisteredError:
        raise _fail("Ya existe un usuario con ese correo.") from None
    typer.echo(f"Gerente creado correctamente: {email.strip().lower()}")
