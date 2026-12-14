import asyncio
import getpass
import os
from typing import Annotated

import typer

from backend.application.auth import CreateInitialManager
from backend.application.auth.create_initial_manager import MIN_PASSWORD_LENGTH
from backend.domain.errors import EmailAlreadyRegisteredError, WeakPasswordError
from backend.infrastructure.config import get_settings
from backend.infrastructure.database.engine import create_engine, create_session_factory
from backend.infrastructure.database.repositories import SqlAlchemyUserRepository
from backend.infrastructure.security import PwdlibPasswordHasher

PASSWORD_ENV_VARIABLE = "STAYSYNC_MANAGER_PASSWORD"

app = typer.Typer(add_completion=False, help="Crea el usuario gerente inicial.")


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


async def _create_manager(full_name: str, email: str, password: str) -> None:
    engine = create_engine(get_settings().database_url)
    try:
        async with create_session_factory(engine)() as session, session.begin():
            use_case = CreateInitialManager(SqlAlchemyUserRepository(session), PwdlibPasswordHasher())
            await use_case.execute(full_name, email, password)
    finally:
        await engine.dispose()


@app.command()
def create_manager(
    name: Annotated[str, typer.Option(help="Nombre completo del gerente.")],
    email: Annotated[str, typer.Option(help="Correo con el que iniciará sesión.")],
) -> None:
    password = _read_password()
    try:
        asyncio.run(_create_manager(name, email, password))
    except WeakPasswordError:
        raise _fail(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.") from None
    except EmailAlreadyRegisteredError:
        raise _fail("Ya existe un usuario con ese correo.") from None
    typer.echo(f"Gerente creado correctamente: {email.strip().lower()}")
