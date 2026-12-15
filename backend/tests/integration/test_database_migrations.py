"""The Alembic migration: no drift against the models, and a full downgrade/upgrade round trip."""

import asyncio

import pytest
from alembic.util.exc import CommandError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.infrastructure.database.migrator import (
    check_models_match_database,
    downgrade_to_base,
)
from tests.integration.conftest import OWNER_DATABASE_URL, prepare_database
from tests.integration.database_helpers import scalar, scalars, transaction


async def test_models_and_migrated_database_have_no_differences(engine: AsyncEngine):
    # Alembic runs its own event loop, so it has to run outside the test's loop.
    await asyncio.to_thread(check_models_match_database, OWNER_DATABASE_URL)


async def test_check_detects_drift(engine: AsyncEngine):
    async with transaction(engine) as connection:
        await connection.execute(text("ALTER TABLE hotels ALTER COLUMN status SET DEFAULT 'trial'"))
    try:
        with pytest.raises(CommandError, match="New upgrade operations detected"):
            await asyncio.to_thread(check_models_match_database, OWNER_DATABASE_URL)
    finally:
        async with transaction(engine) as connection:
            await connection.execute(
                text("ALTER TABLE hotels ALTER COLUMN status SET DEFAULT 'active'")
            )


async def test_downgrade_to_base_and_upgrade_again(engine: AsyncEngine):
    await asyncio.to_thread(downgrade_to_base, OWNER_DATABASE_URL)
    async with transaction(engine) as connection:
        leftovers = await scalars(
            connection,
            "SELECT c.relname FROM pg_class c WHERE c.relnamespace = 'public'::regnamespace "
            "AND c.relname NOT LIKE 'alembic_version%' AND c.relkind IN ('r', 'v', 'S', 'i')",
        )
        functions = await scalars(
            connection,
            "SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace",
        )
        enums = await scalars(
            connection,
            "SELECT typname FROM pg_type WHERE typtype = 'e' AND typnamespace = 'public'::regnamespace",
        )
        # The cluster-wide roles survive: other databases may use them.
        roles = await scalar(
            connection,
            "SELECT count(*) FROM pg_roles WHERE rolname IN ('staysync_app', 'staysync_platform')",
        )
    assert leftovers == [] and functions == [] and enums == []
    assert roles == 2

    # Upgrading again (also with the roles already existing) works and leaves the schema without drift.
    await asyncio.to_thread(prepare_database)
    await asyncio.to_thread(check_models_match_database, OWNER_DATABASE_URL)
    async with transaction(engine) as connection:
        assert (
            await scalar(
                connection, "SELECT count(*) FROM pg_policies WHERE policyname = 'tenant_isolation'"
            )
            == 25
        )
