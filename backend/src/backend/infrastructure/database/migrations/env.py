"""Alembic environment (async). Used by `staysync-migrate` and by `alembic` in development.

It always connects with the OWNER role (STAYSYNC_MIGRATIONS_DATABASE_URL), never with the app roles.
"""

import asyncio
from typing import Any

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from backend.infrastructure.config import get_settings
from backend.infrastructure.database import models  # noqa: F401  (registers the tables)
from backend.infrastructure.database.base import Base

config = context.config
target_metadata = Base.metadata


def _database_url() -> str:
    return (
        config.get_main_option("sqlalchemy.url") or get_settings().require_migrations_database_url()
    )


# `alembic check` must report no drift after `upgrade head`. Types and server defaults are compared;
# the lower(email) indexes, the exclusion constraint and the partial indexes need no special
# handling in the installed Alembic. Views, functions, roles, policies and grants are not tables,
# so autogenerate ignores them (the migration creates them by hand).
# tests/integration/test_database_migrations.py enforces the "no drift" rule.
COMPARE_OPTIONS: dict[str, Any] = {
    "target_metadata": target_metadata,
    "compare_type": True,
    "compare_server_default": True,
}


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **COMPARE_OPTIONS,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, **COMPARE_OPTIONS)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(_database_url(), poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
