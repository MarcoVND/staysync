from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.infrastructure.config import Settings


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(database_url, pool_pre_ping=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


# Two independent pools, one per database role (TEC-02): the hotels API (`staysync_app`) and the
# StaySync admin panel (`staysync_platform`). Neither connects as the schema owner.


def create_app_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(create_engine(settings.database_url))


def create_platform_session_factory(settings: Settings) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(create_engine(settings.require_platform_database_url()))


@asynccontextmanager
async def command_session(database_url: str) -> AsyncIterator[AsyncSession]:
    """One transaction for a console command; its own pool is disposed at the end."""
    engine = create_engine(database_url)
    try:
        async with create_session_factory(engine)() as session, session.begin():
            yield session
    finally:
        await engine.dispose()
