import typer

from backend.infrastructure.push.vapid_keys import generate_vapid_keys

app = typer.Typer(add_completion=False, help="Genera las claves VAPID de las notificaciones push.")


@app.command()
def main() -> None:
    """Imprime las variables para copiarlas al .env. No guarda nada.

    Cambiar las claves invalida las suscripciones: cada dispositivo se suscribe de nuevo al abrir la app.
    """
    keys = generate_vapid_keys()
    typer.echo(f"STAYSYNC_VAPID_PUBLIC_KEY={keys.public_key}")
    typer.echo(f"STAYSYNC_VAPID_PRIVATE_KEY={keys.private_key}")
    typer.echo("STAYSYNC_VAPID_SUBJECT=mailto:soporte@tu-dominio.mx")
