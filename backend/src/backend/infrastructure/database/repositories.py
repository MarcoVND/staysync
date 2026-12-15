from datetime import datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    EmailAlreadyRegisteredError,
    HotelSlugAlreadyExistsError,
    InvalidReferenceError,
)
from backend.domain.ports import (
    HotelRepository,
    UserRepository,
    UserSessionRepository,
)
from backend.domain.sessions import NewUserSession, UserSession
from backend.domain.users import NewUser, User
from backend.infrastructure.database.models import HotelModel, UserModel, UserSessionModel

EMAIL_UNIQUE_INDEX_NAME = "users_email_lower_uq"
HOTEL_SLUG_UNIQUE_CONSTRAINT_NAME = "hotels_slug_key"
FOREIGN_KEY_VIOLATION_SQLSTATE = "23503"


def is_foreign_key_violation(error: IntegrityError) -> bool:
    return getattr(error.orig, "sqlstate", None) == FOREIGN_KEY_VIOLATION_SQLSTATE


def _to_user(model: UserModel) -> User:
    return User(
        id=model.id,
        hotel_id=model.hotel_id,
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
    """Users of the hotel set in the transaction's tenant context (row-level security does the filtering)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        model = await self._session.get(UserModel, user_id)
        return _to_user(model) if model is not None else None

    async def get_by_email(self, normalized_email: str) -> User | None:
        model = (
            await self._session.execute(
                select(UserModel).where(func.lower(UserModel.email) == normalized_email)
            )
        ).scalar_one_or_none()
        return _to_user(model) if model is not None else None

    async def find_hotel_id_by_email(self, normalized_email: str) -> int | None:
        # The hotel of a user is unknown before logging in: this SECURITY DEFINER function finds it
        # (case insensitive). It does not set the tenant context; the caller does that explicitly.
        found = (
            await self._session.execute(
                text("SELECT hotel_id, hotel_status FROM auth_find_user_by_email(:email)"),
                {"email": normalized_email},
            )
        ).one_or_none()
        if found is None or not HotelStatus(found.hotel_status).allows_login:
            return None
        return int(found.hotel_id)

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
            # Composite FK (hotel_id, location_id): a location of another hotel does not match.
            if is_foreign_key_violation(error):
                raise InvalidReferenceError("location_id") from error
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
        model = (
            await self._session.execute(
                select(UserSessionModel).where(UserSessionModel.refresh_token_hash == token_hash)
            )
        ).scalar_one_or_none()
        return _to_user_session(model) if model is not None else None

    async def find_hotel_id_by_token_hash(self, token_hash: str) -> int | None:
        # SECURITY DEFINER lookup: the session cannot be read before knowing its hotel.
        # It does not set the tenant context; the request's hotel scope does that explicitly.
        found = (
            await self._session.execute(
                text("SELECT hotel_id FROM auth_find_session(:token_hash)"),
                {"token_hash": token_hash},
            )
        ).one_or_none()
        return int(found.hotel_id) if found is not None else None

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


class SqlAlchemyHotelRepository(HotelRepository):
    """Hotels as seen by the admin panel (`staysync_platform`): all of them are visible."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_id_by_slug(self, slug: str) -> int | None:
        return (
            await self._session.execute(select(HotelModel.id).where(HotelModel.slug == slug))
        ).scalar_one_or_none()

    async def provision(self, name: str, slug: str, timezone: str) -> int:
        try:
            # A savepoint keeps the caller's transaction usable if the slug is taken.
            async with self._session.begin_nested():
                result = await self._session.execute(
                    text("SELECT provision_hotel(:name, :slug, :timezone)"),
                    {"name": name, "slug": slug, "timezone": timezone},
                )
        except IntegrityError as error:
            if HOTEL_SLUG_UNIQUE_CONSTRAINT_NAME in str(error.orig):
                raise HotelSlugAlreadyExistsError from error
            raise
        return int(result.scalar_one())
