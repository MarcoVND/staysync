from datetime import datetime

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import AuthTokenPurpose
from backend.domain.ports import AuthTokenRepository
from backend.domain.tokens import NewAuthToken
from backend.infrastructure.database.models import AuthTokenModel


class SqlAlchemyAuthTokenRepository(AuthTokenRepository):
    """Inserts and updates in the session (transaction) of the operation; `hotel_id` is the column default."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, new_token: NewAuthToken) -> None:
        await self._session.execute(
            insert(AuthTokenModel).values(
                user_id=new_token.user_id,
                purpose=new_token.purpose,
                token_hash=new_token.token_hash,
                expires_at=new_token.expires_at,
            )
        )

    async def mark_unused_as_used(
        self, user_id: int, purpose: AuthTokenPurpose, used_at: datetime
    ) -> int:
        result = await self._session.execute(
            update(AuthTokenModel)
            .where(
                AuthTokenModel.user_id == user_id,
                AuthTokenModel.purpose == purpose,
                AuthTokenModel.used_at.is_(None),
            )
            .values(used_at=used_at)
            .returning(AuthTokenModel.id)
        )
        return len(result.all())
