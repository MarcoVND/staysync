from datetime import datetime

from sqlalchemy import ColumnElement, cast, delete, func, select
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.auth import LoginAttemptWindow
from backend.domain.enums import LoginScope
from backend.domain.ports import LoginAttemptRepository
from backend.infrastructure.database.models import LoginAttemptModel


def _same_key(scope: LoginScope, email: str, ip_address: str | None) -> list[ColumnElement[bool]]:
    return [
        LoginAttemptModel.scope == scope,
        func.lower(LoginAttemptModel.email) == email,
        LoginAttemptModel.ip_address.is_not_distinct_from(
            cast(ip_address, INET) if ip_address is not None else None
        ),
    ]


class SqlAlchemyLoginAttemptRepository(LoginAttemptRepository):
    """Every operation runs in its OWN transaction.

    A failed login makes the request raise, which rolls the request's transaction back: the attempt
    must be committed on its own or it would never be counted.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def window(
        self, scope: LoginScope, email: str, ip_address: str | None, since: datetime
    ) -> LoginAttemptWindow:
        async with self._session_factory() as session, session.begin():
            row = (
                await session.execute(
                    select(func.count(), func.min(LoginAttemptModel.attempted_at)).where(
                        *_same_key(scope, email, ip_address),
                        LoginAttemptModel.attempted_at > since,
                    )
                )
            ).one()
        return LoginAttemptWindow(count=int(row[0]), oldest_attempt_at=row[1])

    async def record_failure(
        self,
        scope: LoginScope,
        email: str,
        ip_address: str | None,
        attempted_at: datetime,
        purge_before: datetime,
    ) -> None:
        async with self._session_factory() as session, session.begin():
            session.add(
                LoginAttemptModel(
                    scope=scope, email=email, ip_address=ip_address, attempted_at=attempted_at
                )
            )
            await session.execute(
                delete(LoginAttemptModel).where(LoginAttemptModel.attempted_at < purge_before)
            )

    async def clear(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        async with self._session_factory() as session, session.begin():
            await session.execute(
                delete(LoginAttemptModel).where(*_same_key(scope, email, ip_address))
            )
