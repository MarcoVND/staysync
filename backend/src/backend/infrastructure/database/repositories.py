from datetime import datetime

from sqlalchemy import ColumnElement, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    EmailAlreadyRegisteredError,
    HotelSlugAlreadyExistsError,
    InvalidReferenceError,
)
from backend.domain.hotels import HotelAccess
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import HotelRepository, UserRepository
from backend.domain.users import NewUser, User, UserFilters, UserStatus, UserUpdate
from backend.infrastructure.database.models import HotelModel, LocationModel, UserModel

EMAIL_UNIQUE_INDEX_NAME = "users_email_lower_uq"
HOTEL_SLUG_UNIQUE_CONSTRAINT_NAME = "hotels_slug_key"
FOREIGN_KEY_VIOLATION_SQLSTATE = "23503"


def is_foreign_key_violation(error: IntegrityError) -> bool:
    return getattr(error.orig, "sqlstate", None) == FOREIGN_KEY_VIOLATION_SQLSTATE


def _to_user(model: UserModel, location_name: str | None = None) -> User:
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
        location_name=location_name,
    )


def _user_conditions(filters: UserFilters) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if filters.role is not None:
        conditions.append(UserModel.role == filters.role)
    match filters.status:
        case UserStatus.ACTIVE:
            conditions += [UserModel.is_active.is_(True), UserModel.password_hash.is_not(None)]
        case UserStatus.INACTIVE:
            conditions.append(UserModel.is_active.is_(False))
        case UserStatus.PENDING:
            conditions += [UserModel.is_active.is_(True), UserModel.password_hash.is_(None)]
    return conditions


class SqlAlchemyUserRepository(UserRepository):
    """Users of the hotel set in the transaction's tenant context (row-level security does the filtering)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        return await self._find(UserModel.id == user_id)

    async def get_by_email(self, normalized_email: str) -> User | None:
        return await self._find(func.lower(UserModel.email) == normalized_email)

    async def _find(self, condition: ColumnElement[bool]) -> User | None:
        # The location is optional (only housekeeping always has one); its name travels with the user.
        row = (
            await self._session.execute(
                select(UserModel, LocationModel.name)
                .outerjoin(LocationModel, LocationModel.id == UserModel.location_id)
                .where(condition)
            )
        ).one_or_none()
        return _to_user(row[0], row[1]) if row is not None else None

    async def find_hotel_access_by_email(self, normalized_email: str) -> HotelAccess | None:
        # The hotel of a user is unknown before logging in: this SECURITY DEFINER function finds it
        # (case insensitive). It does not set the tenant context; the caller does that explicitly.
        found = (
            await self._session.execute(
                text("SELECT hotel_id, hotel_status FROM auth_find_user_by_email(:email)"),
                {"email": normalized_email},
            )
        ).one_or_none()
        if found is None:
            return None
        return HotelAccess(hotel_id=int(found.hotel_id), status=HotelStatus(found.hotel_status))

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

    async def update(self, user_id: int, new_values: UserUpdate) -> User:
        try:
            await self._session.execute(
                update(UserModel)
                .where(UserModel.id == user_id)
                .values(
                    full_name=new_values.full_name,
                    email=new_values.email,
                    role=new_values.role,
                    location_id=new_values.location_id,
                )
            )
        except IntegrityError as error:
            if EMAIL_UNIQUE_INDEX_NAME in str(error.orig):
                raise EmailAlreadyRegisteredError from error
            if is_foreign_key_violation(error):
                raise InvalidReferenceError("location_id") from error
            raise
        updated = await self.get_by_id(user_id)
        if updated is None:  # the caller loaded the user in this same transaction
            raise LookupError(f"User {user_id} disappeared during its update")
        return updated

    async def set_active(self, user_id: int, is_active: bool) -> None:
        await self._session.execute(
            update(UserModel).where(UserModel.id == user_id).values(is_active=is_active)
        )

    async def list_page(self, filters: UserFilters, page_request: PageRequest) -> Page[User]:
        conditions = _user_conditions(filters)
        total = (
            await self._session.execute(select(func.count(UserModel.id)).where(*conditions))
        ).scalar_one()
        rows = await self._session.execute(
            select(UserModel, LocationModel.name)
            .outerjoin(LocationModel, LocationModel.id == UserModel.location_id)
            .where(*conditions)
            .order_by(func.lower(UserModel.full_name), UserModel.id)
            .limit(page_request.page_size)
            .offset(page_request.offset)
        )
        return Page(
            items=tuple(_to_user(row[0], row[1]) for row in rows),
            total=total,
            page=page_request.page,
            page_size=page_request.page_size,
        )

    async def update_last_login(self, user_id: int, logged_in_at: datetime) -> None:
        await self._session.execute(
            update(UserModel).where(UserModel.id == user_id).values(last_login_at=logged_in_at)
        )

    async def set_password_hash(self, user_id: int, password_hash: str) -> None:
        await self._session.execute(
            update(UserModel).where(UserModel.id == user_id).values(password_hash=password_hash)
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
