from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.ports import HotelReservationScope, HotelReservationScopeFactory
from backend.infrastructure.database.audit import SqlAlchemyAuditLog
from backend.infrastructure.database.reservation_repository import SqlAlchemyReservationRepository
from backend.infrastructure.database.tenant_context import hotel_transaction


class SqlAlchemyHotelReservationScopeFactory(HotelReservationScopeFactory):
    """A transaction per hotel, with the hotel set through the tenant context (row-level security)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def open(self, hotel_id: int) -> AsyncIterator[HotelReservationScope]:
        async with hotel_transaction(self._session_factory, hotel_id) as session:
            yield HotelReservationScope(
                reservations=SqlAlchemyReservationRepository(session),
                audit_log=SqlAlchemyAuditLog(session),
            )
