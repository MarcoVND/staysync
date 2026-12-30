from datetime import datetime

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import PlatformAuthTokenRepository
from backend.domain.tokens import AuthToken, NewAuthToken
from backend.infrastructure.database.models import PlatformAuthTokenModel


class SqlAlchemyPlatformAuthTokenRepository(PlatformAuthTokenRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, new_token: NewAuthToken) -> None:
        await self._session.execute(
            insert(PlatformAuthTokenModel).values(
                platform_user_id=new_token.user_id,
                purpose=new_token.purpose,
                token_hash=new_token.token_hash,
                expires_at=new_token.expires_at,
            )
        )

    async def get_by_hash(self, token_hash: str) -> AuthToken | None:
        model = (
            await self._session.execute(
                select(PlatformAuthTokenModel).where(
                    PlatformAuthTokenModel.token_hash == token_hash
                )
            )
        ).scalar_one_or_none()
        if model is None:
            return None
        return AuthToken(
            id=model.id,
            user_id=model.platform_user_id,
            purpose=model.purpose,
            expires_at=model.expires_at,
            used_at=model.used_at,
        )

    async def mark_as_used(self, token_id: int, used_at: datetime) -> bool:
        result = await self._session.execute(
            update(PlatformAuthTokenModel)
            .where(PlatformAuthTokenModel.id == token_id, PlatformAuthTokenModel.used_at.is_(None))
            .values(used_at=used_at)
            .returning(PlatformAuthTokenModel.id)
        )
        return result.first() is not None

    async def mark_all_unused_as_used(self, user_id: int, used_at: datetime) -> int:
        result = await self._session.execute(
            update(PlatformAuthTokenModel)
            .where(
                PlatformAuthTokenModel.platform_user_id == user_id,
                PlatformAuthTokenModel.used_at.is_(None),
            )
            .values(used_at=used_at)
            .returning(PlatformAuthTokenModel.id)
        )
        return len(result.all())
