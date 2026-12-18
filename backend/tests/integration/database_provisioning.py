"""One test database per pytest-xdist worker, cloned from a migrated template.

Without xdist (plain `pytest` or `-n 0`) nothing here runs: the tests use the database named in the
`STAYSYNC_*DATABASE_URL` variables, as always. With xdist, each worker `gwN` uses `<base>_gwN`:

1. Under a cluster-wide advisory lock, the first worker of the run migrates `<base>_template` (the roles
   are created by the migration and get their passwords there, once; roles are global to the cluster).
2. Under the same lock, each worker drops and recreates its own database with `CREATE DATABASE ... TEMPLATE`.
   The lock guarantees that nobody is connected to the template while it is being copied.

Advisory locks, `FOR UPDATE` and every other lock live inside one database, so workers never block each other.
"""

import asyncio
import os
from collections.abc import Callable

from sqlalchemy import text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from backend.infrastructure.database.migrator import set_role_passwords, upgrade_to_head

XDIST_WORKER_ENV = "PYTEST_XDIST_WORKER"
MAINTENANCE_DATABASE = "postgres"
TEMPLATE_SUFFIX = "template"
# Cluster-wide key (advisory locks on the maintenance database are shared by every worker and CI step).
PROVISIONING_LOCK_KEY = 7_340_011_052


def current_xdist_worker() -> str | None:
    """`gw0`, `gw1`... inside an xdist worker; None in a normal run (also with `-n 0`)."""
    return os.environ.get(XDIST_WORKER_ENV)


def database_url_for_worker(database_url: str, worker: str | None) -> str:
    """The same URL pointing to the worker's own database (unchanged without a worker)."""
    if worker is None:
        return database_url
    url = make_url(database_url)
    return url.set(database=f"{url.database}_{worker}").render_as_string(hide_password=False)


def template_url(database_url: str) -> URL:
    url = make_url(database_url)
    return url.set(database=f"{url.database}_{TEMPLATE_SUFFIX}")


async def _database_comment(connection: AsyncConnection, database: str) -> str | None:
    return (
        await connection.execute(
            text(
                "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = :name"
            ),
            {"name": database},
        )
    ).scalar_one_or_none()


async def _ensure_template(
    connection: AsyncConnection,
    base_owner_url: str,
    run_id: str,
    prepare_template: Callable[[str], None],
) -> str:
    """Migrate the template once per run (the comment of the database stores the run that built it)."""
    template = template_url(base_owner_url)
    name = template.database or ""
    if await _database_comment(connection, name) != run_id:
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await connection.execute(text(f'CREATE DATABASE "{name}"'))
        # Alembic runs its own event loop: keep it out of this one.
        await asyncio.to_thread(prepare_template, template.render_as_string(hide_password=False))
        await connection.execute(text(f"COMMENT ON DATABASE \"{name}\" IS '{run_id}'"))
    return name


async def _provision(
    owner_url: str, worker: str, run_id: str, prepare_template: Callable[[str], None]
) -> None:
    url = make_url(owner_url)
    worker_database = f"{url.database}_{worker}"
    maintenance = create_async_engine(
        url.set(database=MAINTENANCE_DATABASE), poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with maintenance.connect() as connection:
            await connection.execute(
                text("SELECT pg_advisory_lock(:key)"), {"key": PROVISIONING_LOCK_KEY}
            )
            try:
                template = await _ensure_template(connection, owner_url, run_id, prepare_template)
                await connection.execute(
                    text(f'DROP DATABASE IF EXISTS "{worker_database}" WITH (FORCE)')
                )
                await connection.execute(
                    text(f'CREATE DATABASE "{worker_database}" TEMPLATE "{template}"')
                )
            finally:
                await connection.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": PROVISIONING_LOCK_KEY}
                )
    finally:
        await maintenance.dispose()


def provision_worker_database(
    base_owner_url: str, worker: str, run_id: str, app_password: str, platform_password: str
) -> None:
    """Create (or recreate) the worker's database from the migrated template. Safe to call concurrently."""

    def prepare_template(template_owner_url: str) -> None:
        upgrade_to_head(template_owner_url)
        set_role_passwords(
            template_owner_url, app_password=app_password, platform_password=platform_password
        )

    asyncio.run(_provision(base_owner_url, worker, run_id, prepare_template))
