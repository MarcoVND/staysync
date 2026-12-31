import asyncio
from typing import Annotated

import typer

from backend.application.platform_passwords import (
    CreateSuperAdmin,
    IssuePlatformSetupLink,
    PlatformSetupPolicy,
)
from backend.domain.errors import (
    ConflictError,
    EmailAlreadyRegisteredError,
    InvalidEmailRecipientError,
)
from backend.infrastructure.clock import SystemClock
from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.audit import SqlAlchemyPlatformAuditLog
from backend.infrastructure.database.engine import command_session
from backend.infrastructure.database.platform_auth_tokens import (
    SqlAlchemyPlatformAuthTokenRepository,
)
from backend.infrastructure.database.platform_user_repository import (
    SqlAlchemyPlatformUserRepository,
)
from backend.infrastructure.security import SecretsTokenGenerator, Sha256TokenHasher

app = typer.Typer(add_completion=False, help="Crea el primer super admin del panel de StaySync.")


def _fail(message: str) -> typer.Exit:
    typer.secho(f"Error: {message}", fg=typer.colors.RED, err=True)
    return typer.Exit(code=1)


async def _create_super_admin(full_name: str, email: str, force: bool) -> str:
    settings = get_settings()
    policy = PlatformSetupPolicy(
        settings.require_public_app_url(), settings.account_setup_token_lifetime
    )
    async with command_session(settings.require_platform_database_url()) as session:
        issue_link = IssuePlatformSetupLink(
            SqlAlchemyPlatformAuthTokenRepository(session),
            SecretsTokenGenerator(),
            Sha256TokenHasher(),
            SystemClock(),
            policy,
        )
        use_case = CreateSuperAdmin(
            SqlAlchemyPlatformUserRepository(session),
            issue_link,
            SqlAlchemyPlatformAuditLog(session),
        )
        return await use_case.execute(full_name, email, force=force)


@app.command()
def create_super_admin(
    name: Annotated[str, typer.Option(help="Nombre completo.")],
    email: Annotated[str, typer.Option(help="Correo con el que iniciará sesión en el panel.")],
    force: Annotated[
        bool, typer.Option("--force", help="Continúa aunque ya exista un super admin activo.")
    ] = False,
) -> None:
    try:
        link = asyncio.run(_create_super_admin(name, email, force))
    except MissingSettingError as error:
        raise _fail(str(error)) from None
    except ConflictError:
        raise _fail(
            "Ya existe un super admin activo. Usa --force si necesitas otro acceso."
        ) from None
    except EmailAlreadyRegisteredError:
        raise _fail("Ya existe un miembro del equipo con ese correo.") from None
    except InvalidEmailRecipientError:
        raise _fail("El correo no es válido.") from None
    hours = get_settings().account_setup_token_lifetime_hours
    typer.echo("Super admin listo. Define la contraseña con este enlace de un solo uso")
    typer.echo(f"(vence en {hours} horas; no lo compartas):")
    typer.echo(link)
