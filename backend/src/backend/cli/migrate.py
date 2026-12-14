import typer

from backend.infrastructure.config import get_settings
from backend.infrastructure.database.migrator import upgrade_to_head

app = typer.Typer(add_completion=False, help="Aplica las migraciones de la base de datos.")


@app.command()
def migrate() -> None:
    upgrade_to_head(get_settings().database_url)
    typer.echo("Migraciones aplicadas.")
