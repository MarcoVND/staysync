import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.ports import DatabaseHealthCheck

logger = logging.getLogger(__name__)


class SqlAlchemyDatabaseHealthCheck(DatabaseHealthCheck):
    """Runs `SELECT 1` on the hotels API pool."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def is_available(self) -> bool:
        try:
            async with self._session_factory() as session:
                await session.execute(text("SELECT 1"))
        except Exception:
            logger.exception("La comprobación de la base de datos falló.")
            return False
        return True
