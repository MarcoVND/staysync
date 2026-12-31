"""The hotels section of the StaySync admin panel (HU-39), with the role `staysync_platform`.

`hotels` is read through `hotels_platform_select` and written through `hotels_platform_update`,
without a hotel context. Only the managers need one, set for that read and cleared right after.
"""

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import HotelStatus
from backend.domain.guests.search import search_terms
from backend.domain.hotels import (
    HotelContact,
    HotelFilters,
    HotelManager,
    HotelRecord,
    PlatformLogRecord,
)
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import (
    HotelManagerDirectory,
    PlatformAuditHistory,
    PlatformHotelRepository,
)
from backend.domain.users import UserRole
from backend.infrastructure.database.models import (
    HotelModel,
    PlatformAuditLogModel,
    PlatformUserModel,
    UserModel,
)
from backend.infrastructure.database.tenant_context import PostgresTenantContext
from backend.infrastructure.database.text_search import every_term_in_any


def _to_record(model: HotelModel) -> HotelRecord:
    return HotelRecord(
        id=model.id,
        name=model.name,
        slug=model.slug,
        status=model.status,
        contact_email=model.contact_email,
        contact_phone=model.contact_phone,
        created_at=model.created_at,
    )


class SqlAlchemyPlatformHotelRepository(PlatformHotelRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_page(
        self, filters: HotelFilters, page_request: PageRequest
    ) -> Page[HotelRecord]:
        conditions = []
        terms = search_terms(filters.search)
        if terms:
            conditions.append(every_term_in_any(terms, (HotelModel.name, HotelModel.slug)))
        if filters.status is not None:
            conditions.append(HotelModel.status == filters.status)
        total = (
            await self._session.execute(
                select(func.count()).select_from(HotelModel).where(*conditions)
            )
        ).scalar_one()
        models = (
            await self._session.execute(
                select(HotelModel)
                .where(*conditions)
                .order_by(func.lower(HotelModel.name), HotelModel.id)
                .offset(page_request.offset)
                .limit(page_request.page_size)
            )
        ).scalars()
        return Page(
            items=tuple(_to_record(model) for model in models),
            total=total,
            page=page_request.page,
            page_size=page_request.page_size,
        )

    async def get_by_id(self, hotel_id: int) -> HotelRecord | None:
        model = (
            await self._session.execute(
                select(HotelModel)
                .where(HotelModel.id == hotel_id)
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return _to_record(model) if model is not None else None

    async def lock(self, hotel_id: int) -> HotelRecord | None:
        model = (
            await self._session.execute(
                select(HotelModel)
                .where(HotelModel.id == hotel_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).scalar_one_or_none()
        return _to_record(model) if model is not None else None

    async def update_contact(self, hotel_id: int, contact: HotelContact) -> HotelRecord:
        model = (
            await self._session.execute(
                update(HotelModel)
                .where(HotelModel.id == hotel_id)
                .values(
                    name=contact.name,
                    contact_email=contact.contact_email,
                    contact_phone=contact.contact_phone,
                    updated_at=func.now(),
                )
                .returning(HotelModel)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        return _to_record(model)

    async def set_status(self, hotel_id: int, status: HotelStatus) -> HotelRecord:
        model = (
            await self._session.execute(
                update(HotelModel)
                .where(HotelModel.id == hotel_id)
                .values(status=status)
                .returning(HotelModel)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        return _to_record(model)

    async def slug_exists(self, slug: str) -> bool:
        found = await self._session.execute(select(HotelModel.id).where(HotelModel.slug == slug))
        return found.first() is not None

    async def set_initial_values(
        self, hotel_id: int, status: HotelStatus, contact: HotelContact
    ) -> HotelRecord:
        model = (
            await self._session.execute(
                update(HotelModel)
                .where(HotelModel.id == hotel_id)
                .values(
                    status=status,
                    name=contact.name,
                    contact_email=contact.contact_email,
                    contact_phone=contact.contact_phone,
                )
                .returning(HotelModel)
                .execution_options(populate_existing=True)
            )
        ).scalar_one()
        return _to_record(model)


class SqlAlchemyHotelManagerDirectory(HotelManagerDirectory):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def managers_of(self, hotel_id: int) -> tuple[HotelManager, ...]:
        # `users` has row-level security: without the hotel in the transaction it looks empty.
        await PostgresTenantContext(self._session).activate(hotel_id)
        try:
            rows = (
                await self._session.execute(
                    select(
                        UserModel.id,
                        UserModel.full_name,
                        UserModel.email,
                        UserModel.is_active,
                        UserModel.last_login_at,
                        UserModel.password_hash.is_not(None).label("has_password"),
                    )
                    .where(UserModel.role == UserRole.MANAGER)
                    .order_by(func.lower(UserModel.full_name), UserModel.id)
                )
            ).all()
        finally:
            # Leaves the rest of the request without a hotel, as every other panel query expects.
            await self._session.execute(text("SELECT set_config('app.hotel_id', '', true)"))
        return tuple(
            HotelManager(
                id=row.id,
                full_name=row.full_name,
                email=row.email,
                is_active=row.is_active,
                last_login_at=row.last_login_at,
                has_password=row.has_password,
            )
            for row in rows
        )


class SqlAlchemyPlatformAuditHistory(PlatformAuditHistory):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def recent_for_hotel(self, hotel_id: int, limit: int) -> tuple[PlatformLogRecord, ...]:
        rows = (
            await self._session.execute(
                select(PlatformAuditLogModel, PlatformUserModel.full_name)
                .outerjoin(
                    PlatformUserModel,
                    PlatformUserModel.id == PlatformAuditLogModel.platform_user_id,
                )
                .where(PlatformAuditLogModel.hotel_id == hotel_id)
                .order_by(PlatformAuditLogModel.created_at.desc(), PlatformAuditLogModel.id.desc())
                .limit(limit)
            )
        ).all()
        return tuple(
            PlatformLogRecord(
                id=entry.id,
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                actor_name=actor_name,
                old_values=entry.old_values,
                new_values=entry.new_values,
                created_at=entry.created_at,
            )
            for entry, actor_name in rows
        )
