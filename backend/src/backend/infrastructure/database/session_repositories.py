from datetime import datetime
from typing import Any

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import PlatformSessionRepository, SessionRepository, UserSessionRepository
from backend.domain.sessions import NewSession, Session
from backend.infrastructure.database.models import PlatformSessionModel, UserSessionModel

SessionModel = UserSessionModel | PlatformSessionModel


def _to_session(model: SessionModel, owner_id: int) -> Session:
    return Session(
        id=model.id,
        owner_id=owner_id,
        refresh_token_hash=model.refresh_token_hash,
        created_at=model.created_at,
        last_activity_at=model.last_activity_at,
        expires_at=model.expires_at,
        revoked_at=model.revoked_at,
        user_agent=model.user_agent,
        ip_address=str(model.ip_address) if model.ip_address is not None else None,
    )


class _SqlAlchemySessionRepository(SessionRepository):
    """Shared SQL of `user_sessions` and `platform_sessions`: they only differ in the owner column."""

    # `Any`: the two models share these columns but not a base class the type checker can use.
    _model: Any
    # Read it through the class (`type(self)`): on an instance a mapped column is a descriptor.
    _owner_column: Any
    _owner_field: str

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _owner_id(self, model: SessionModel) -> int:
        owner_id: int = getattr(model, self._owner_field)
        return owner_id

    async def add(self, new_session: NewSession) -> Session:
        model: SessionModel = self._model(
            **{self._owner_field: new_session.owner_id},
            refresh_token_hash=new_session.refresh_token_hash,
            user_agent=new_session.user_agent,
            ip_address=new_session.ip_address,
            created_at=new_session.created_at,
            last_activity_at=new_session.created_at,
            expires_at=new_session.expires_at,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_session(model, self._owner_id(model))

    async def get_by_id(self, session_id: int) -> Session | None:
        model: SessionModel | None = await self._session.get(self._model, session_id)
        return _to_session(model, self._owner_id(model)) if model is not None else None

    async def rotate_refresh_token(
        self, session_id: int, expected_hash: str, new_hash: str, activity_at: datetime
    ) -> bool:
        result = await self._session.execute(
            update(self._model)
            .where(
                self._model.id == session_id,
                self._model.refresh_token_hash == expected_hash,
                self._model.revoked_at.is_(None),
            )
            .values(refresh_token_hash=new_hash, last_activity_at=activity_at)
        )
        return bool(result.rowcount == 1)  # type: ignore[attr-defined]

    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None:
        await self._session.execute(
            update(self._model)
            .where(self._model.id == session_id)
            .values(last_activity_at=activity_at)
        )

    async def revoke(self, session_id: int, revoked_at: datetime) -> None:
        await self._session.execute(
            update(self._model)
            .where(self._model.id == session_id, self._model.revoked_at.is_(None))
            .values(revoked_at=revoked_at)
        )

    async def revoke_all_for_owner(
        self, owner_id: int, revoked_at: datetime, except_session_id: int | None = None
    ) -> int:
        statement = update(self._model).where(
            type(self)._owner_column == owner_id, self._model.revoked_at.is_(None)
        )
        if except_session_id is not None:
            statement = statement.where(self._model.id != except_session_id)
        result = await self._session.execute(statement.values(revoked_at=revoked_at))
        return int(result.rowcount)  # type: ignore[attr-defined]


class SqlAlchemyUserSessionRepository(_SqlAlchemySessionRepository, UserSessionRepository):
    """Sessions of hotel users; row-level security shows only those of the active hotel."""

    _model = UserSessionModel
    _owner_column = UserSessionModel.user_id
    _owner_field = "user_id"


class SqlAlchemyPlatformSessionRepository(_SqlAlchemySessionRepository, PlatformSessionRepository):
    """Sessions of the StaySync team (role `staysync_platform`)."""

    _model = PlatformSessionModel
    _owner_column = PlatformSessionModel.platform_user_id
    _owner_field = "platform_user_id"
