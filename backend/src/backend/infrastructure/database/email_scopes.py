from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.ports import HotelEmailScope, HotelEmailScopeFactory
from backend.infrastructure.database.email_queue import SqlAlchemyEmailOutbox
from backend.infrastructure.database.hotel_profile import SqlAlchemyHotelProfileReader
from backend.infrastructure.database.tenant_context import hotel_transaction


class SqlAlchemyHotelEmailScopeFactory(HotelEmailScopeFactory):
    """A transaction per hotel, with the hotel set through the tenant context (row-level security)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def open(self, hotel_id: int) -> AsyncIterator[HotelEmailScope]:
        async with hotel_transaction(self._session_factory, hotel_id) as session:
            yield HotelEmailScope(
                outbox=SqlAlchemyEmailOutbox(session),
                hotels=SqlAlchemyHotelProfileReader(session),
            )
