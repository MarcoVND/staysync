import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from backend.domain.ports import LeadershipLock

logger = logging.getLogger(__name__)

# Key of the session-level advisory lock that makes the scheduler a single instance (TEC-10).
# The ASCII bytes of "STAYSCHD" read as a bigint (the first byte is below 0x80, so it is positive).
# Every StaySync process that must be unique per database shares this number; never reuse it for
# another lock.
SCHEDULER_ADVISORY_LOCK_KEY = 0x5354415953434844


class PostgresAdvisoryLock(LeadershipLock):
    """`pg_try_advisory_lock` held by a dedicated connection for as long as this process leads.

    The lock belongs to the PostgreSQL session: if this process or its connection dies, the server
    frees it and another instance takes over. The connection is in autocommit so it never sits in an
    open transaction, and `is_held` is simply "the connection still answers" (a session cannot lose
    its advisory lock while it stays alive).
    """

    def __init__(self, engine: AsyncEngine, key: int = SCHEDULER_ADVISORY_LOCK_KEY) -> None:
        self._engine = engine
        self._key = key
        self._connection: AsyncConnection | None = None

    async def try_acquire(self) -> bool:
        if await self.is_held():
            return True
        connection = await self._engine.connect()
        try:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            acquired = bool(
                (
                    await connection.execute(
                        text("SELECT pg_try_advisory_lock(:key)"), {"key": self._key}
                    )
                ).scalar_one()
            )
        except BaseException:
            await self._close(connection)
            raise
        if not acquired:
            await self._close(connection)
            return False
        self._connection = connection
        return True

    async def is_held(self) -> bool:
        if self._connection is None:
            return False
        try:
            await self._connection.execute(text("SELECT 1"))
        except Exception:
            logger.warning("The connection that holds the scheduler lock was lost", exc_info=True)
            connection, self._connection = self._connection, None
            await self._close(connection)
            return False
        return True

    async def release(self) -> None:
        connection, self._connection = self._connection, None
        if connection is None:
            return
        try:
            await connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": self._key})
        except Exception:
            logger.warning("Could not unlock explicitly; closing the connection frees it")
        await self._close(connection)

    @staticmethod
    async def _close(connection: AsyncConnection) -> None:
        try:
            await connection.close()
        except Exception:
            logger.debug("Closing the lock connection failed", exc_info=True)
