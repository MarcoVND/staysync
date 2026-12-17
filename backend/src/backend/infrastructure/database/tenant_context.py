from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.ports import TenantContext


class PostgresTenantContext(TenantContext):
    """Row-level security scope: `app.hotel_id` lives only until the current transaction ends.

    A pooled connection therefore never keeps the hotel of a previous request.
    Queries are never filtered by hotel by hand; the `tenant_isolation` policies do it.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def activate(self, hotel_id: int) -> None:
        await self._session.execute(
            text("SELECT set_config('app.hotel_id', :hotel_id, true)"),
            {"hotel_id": str(hotel_id)},
        )


@asynccontextmanager
async def hotel_transaction(
    session_factory: async_sessionmaker[AsyncSession], hotel_id: int
) -> AsyncIterator[AsyncSession]:
    """A transaction with `app.hotel_id` set to the hotel: commit on exit, roll back if the block raises.

    The way every scheduled task enters a hotel (TEC-10): the scope factories build their
    repositories on the session it yields.
    """
    async with session_factory() as session, session.begin():
        await PostgresTenantContext(session).activate(hotel_id)
        yield session
