import asyncio
from typing import Annotated

import typer

from backend.domain.emails import NewEmail, validate_recipient
from backend.domain.enums import EmailType
from backend.domain.errors import InvalidEmailRecipientError
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.email_queue import SqlAlchemyEmailQueue
from backend.infrastructure.database.engine import command_session
from backend.infrastructure.database.repositories import SqlAlchemyHotelRepository
from backend.infrastructure.database.tenant_context import PostgresTenantContext

app = typer.Typer(
    add_completion=False,
    help="Solo desarrollo: encola un correo de prueba para que lo envíe el worker.",
)


def _fail(message: str) -> typer.Exit:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


async def _enqueue(hotel_slug: str, recipient: str) -> int | None:
    # Needs the schema owner, like `staysync-seed-dev`: it is a development tool.
    async with command_session(get_settings().require_migrations_database_url()) as session:
        hotel_id = await SqlAlchemyHotelRepository(session).find_id_by_slug(hotel_slug)
        if hotel_id is None:
            return None
        await PostgresTenantContext(session).activate(hotel_id)
        return await SqlAlchemyEmailQueue(session).enqueue(
            NewEmail(
                EmailType.PASSWORD_CHANGED,
                recipient,
                {"full_name": "Persona de prueba", "changed_at": "15 de diciembre de 2026, 10:00"},
            )
        )


@app.command()
def send_test_email(
    hotel: Annotated[str, typer.Option(help="Slug del hotel, por ejemplo real-del-gorrion.")],
    to: Annotated[str, typer.Option(help="Correo del destinatario.")],
    yes: Annotated[
        bool, typer.Option("--yes", help="Confirma que la base de datos es de desarrollo.")
    ] = False,
) -> None:
    if not yes:
        raise _fail("este comando es solo para desarrollo. Repite el comando con --yes.")
    try:
        validate_recipient(to)
        email_id = asyncio.run(_enqueue(hotel, to))
    except InvalidEmailRecipientError:
        raise _fail("El correo del destinatario no es válido.") from None
    except MissingSettingError as error:
        raise _fail(str(error)) from None
    if email_id is None:
        raise _fail("No existe un hotel con ese slug.")
    typer.echo(f"Correo de prueba encolado (id {email_id}). El worker lo enviará en unos segundos.")
