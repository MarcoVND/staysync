import typer

from backend.infrastructure.config import MissingSettingError, get_settings
from backend.infrastructure.database.migrator import set_role_passwords, upgrade_to_head

app = typer.Typer(add_completion=False, help="Aplica las migraciones de la base de datos.")


@app.command()
def migrate() -> None:
    """Migra con el rol dueño del esquema y asigna las contraseñas de los roles de la aplicación."""
    settings = get_settings()
    try:
        owner_url = settings.require_migrations_database_url()
    except MissingSettingError as error:
        typer.secho(f"Error: {error}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1) from None

    upgrade_to_head(owner_url)
    typer.echo("Migraciones aplicadas.")

    updated_roles = set_role_passwords(
        owner_url,
        app_password=settings.app_db_password.get_secret_value()
        if settings.app_db_password
        else None,
        platform_password=(
            settings.platform_db_password.get_secret_value()
            if settings.platform_db_password
            else None
        ),
    )
    if updated_roles:
        typer.echo(f"Contraseñas asignadas a los roles: {', '.join(updated_roles)}.")
    else:
        typer.echo(
            "Aviso: no se configuraron contraseñas para los roles de la aplicación; "
            "no podrán iniciar sesión en PostgreSQL."
        )
