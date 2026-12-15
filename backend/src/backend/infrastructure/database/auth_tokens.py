from datetime import datetime

from sqlalchemy import insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import AuthTokenPurpose
from backend.domain.ports import AuthTokenRepository
from backend.domain.tokens import AuthToken, NewAuthToken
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

    async def find_hotel_id_by_hash(self, token_hash: str) -> int | None:
        # SECURITY DEFINER function: the hotel of a link is unknown until it is found.
        found = (
            await self._session.execute(
                text("SELECT hotel_id FROM auth_find_token(:token_hash)"),
                {"token_hash": token_hash},
            )
        ).one_or_none()
        return int(found.hotel_id) if found is not None else None

    async def get_by_hash(self, token_hash: str) -> AuthToken | None:
        model = (
            await self._session.execute(
                select(AuthTokenModel).where(AuthTokenModel.token_hash == token_hash)
            )
        ).scalar_one_or_none()
        if model is None:
            return None
        return AuthToken(
            id=model.id,
            user_id=model.user_id,
            purpose=model.purpose,
            expires_at=model.expires_at,
            used_at=model.used_at,
        )

    async def mark_as_used(self, token_id: int, used_at: datetime) -> bool:
        result = await self._session.execute(
            update(AuthTokenModel)
            .where(AuthTokenModel.id == token_id, AuthTokenModel.used_at.is_(None))
            .values(used_at=used_at)
            .returning(AuthTokenModel.id)
        )
        return result.first() is not None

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

    async def mark_all_unused_as_used(self, user_id: int, used_at: datetime) -> int:
        result = await self._session.execute(
            update(AuthTokenModel)
            .where(AuthTokenModel.user_id == user_id, AuthTokenModel.used_at.is_(None))
            .values(used_at=used_at)
            .returning(AuthTokenModel.id)
        )
        return len(result.all())
