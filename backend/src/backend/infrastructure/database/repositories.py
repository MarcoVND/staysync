from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import EmailAlreadyRegisteredError
from backend.domain.ports import UserRepository, UserSessionRepository
from backend.domain.sessions import NewUserSession, UserSession
from backend.domain.users import NewUser, User
from backend.infrastructure.database.models import UserModel, UserSessionModel

EMAIL_UNIQUE_INDEX_NAME = "users_email_lower_key"


def _to_user(model: UserModel) -> User:
    return User(
        id=model.id,
        full_name=model.full_name,
        email=model.email,
        password_hash=model.password_hash,
        role=model.role,
        location_id=model.location_id,
        is_active=model.is_active,
        last_login_at=model.last_login_at,
    )


def _to_user_session(model: UserSessionModel) -> UserSession:
    return UserSession(
        id=model.id,
        user_id=model.user_id,
        token_hash=model.refresh_token_hash,
        created_at=model.created_at,
        last_activity_at=model.last_activity_at,
        expires_at=model.expires_at,
        revoked_at=model.revoked_at,
        user_agent=model.user_agent,
        ip_address=str(model.ip_address) if model.ip_address is not None else None,
    )


class SqlAlchemyUserRepository(UserRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return _to_user(model) if model is not None else None

    async def get_by_email(self, normalized_email: str) -> User | None:
        result = await self._session.execute(
            select(UserModel).where(func.lower(UserModel.email) == normalized_email)
        )
        model = result.scalar_one_or_none()
        return _to_user(model) if model is not None else None

    async def add(self, new_user: NewUser) -> User:
        model = UserModel(
            full_name=new_user.full_name,
            email=new_user.email,
            password_hash=new_user.password_hash,
            role=new_user.role,
            location_id=new_user.location_id,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            if EMAIL_UNIQUE_INDEX_NAME in str(error.orig):
                raise EmailAlreadyRegisteredError from error
            raise
        await self._session.refresh(model)
        return _to_user(model)

    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None:
        await self._session.execute(
            update(UserModel).where(UserModel.id == user_id).values(last_login_at=logged_in_at)
        )


class SqlAlchemyUserSessionRepository(UserSessionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, new_session: NewUserSession) -> UserSession:
        model = UserSessionModel(
            user_id=new_session.user_id,
            refresh_token_hash=new_session.token_hash,
            user_agent=new_session.user_agent,
            ip_address=new_session.ip_address,
            created_at=new_session.created_at,
            last_activity_at=new_session.created_at,
            expires_at=new_session.expires_at,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_user_session(model)

    async def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        result = await self._session.execute(
            select(UserSessionModel).where(UserSessionModel.refresh_token_hash == token_hash)
        )
        model = result.scalar_one_or_none()
        return _to_user_session(model) if model is not None else None

    async def update_last_activity(self, session_id: int, activity_at: datetime) -> None:
        await self._session.execute(
            update(UserSessionModel)
            .where(UserSessionModel.id == session_id)
            .values(last_activity_at=activity_at)
        )

    async def revoke(self, session_id: int, revoked_at: datetime) -> None:
        await self._session.execute(
            update(UserSessionModel)
            .where(UserSessionModel.id == session_id)
            .values(revoked_at=revoked_at)
        )
