import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

MIGRATIONS_DIRECTORY = Path(__file__).parent / "migrations"
APP_ROLE = "staysync_app"
PLATFORM_ROLE = "staysync_platform"


def build_alembic_config(database_url: str) -> Config:
    """Alembic config built in code so migrations work in an installed (non-editable) package."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    # ConfigParser treats % as interpolation syntax.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade_to_head(database_url: str) -> None:
    command.upgrade(build_alembic_config(database_url), "head")


def downgrade_to_base(database_url: str) -> None:
    command.downgrade(build_alembic_config(database_url), "base")


def check_models_match_database(database_url: str) -> None:
    """Raises alembic.util.CommandError if the models and the migrated database differ."""
    command.check(build_alembic_config(database_url))


async def _set_role_passwords(database_url: str, passwords: dict[str, str]) -> None:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.begin() as connection:
            for role, password in passwords.items():
                # ALTER ROLE does not accept bind parameters: PostgreSQL itself quotes the identifier and
                # the literal (format %I / %L), so the password is never concatenated into SQL by hand.
                statement = (
                    await connection.execute(
                        text(
                            "SELECT format('ALTER ROLE %I WITH LOGIN PASSWORD %L', CAST(:role AS text), CAST(:password AS text))"
                        ),
                        {"role": role, "password": password},
                    )
                ).scalar_one()
                await connection.exec_driver_sql(statement)
    finally:
        await engine.dispose()


def set_role_passwords(
    database_url: str, *, app_password: str | None, platform_password: str | None
) -> list[str]:
    """Give the login passwords to the app roles (the migration creates them without one).

    Returns the names of the roles that were updated. Passwords are never logged or printed.
    """
    passwords = {
        role: password
        for role, password in ((APP_ROLE, app_password), (PLATFORM_ROLE, platform_password))
        if password
    }
    if passwords:
        asyncio.run(_set_role_passwords(database_url, passwords))
    return list(passwords)
