from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import DuplicateNameError
from backend.domain.ports import RoomTypeRepository
from backend.domain.room_types import RoomType, RoomTypeValues
from backend.infrastructure.database.models import RoomModel, RoomTypeModel

ROOM_TYPE_NAME_UNIQUE_INDEX_NAME = "room_types_name_lower_uq"

_ROOMS_COUNT = (
    select(func.count(RoomModel.id))
    .where(RoomModel.room_type_id == RoomTypeModel.id)
    .correlate(RoomTypeModel)
    .scalar_subquery()
)
# The rooms that block deactivating the type: the active ones.
_ACTIVE_ROOMS_COUNT = (
    select(func.count(RoomModel.id))
    .where(RoomModel.room_type_id == RoomTypeModel.id, RoomModel.is_active.is_(True))
    .correlate(RoomTypeModel)
    .scalar_subquery()
)


def _to_room_type(model: RoomTypeModel, rooms_count: int, active_rooms_count: int) -> RoomType:
    return RoomType(
        id=model.id,
        name=model.name,
        category=model.category,
        description=model.description,
        included_capacity=model.included_capacity,
        max_capacity=model.max_capacity,
        base_price=model.base_price,
        extra_person_price=model.extra_person_price,
        is_active=model.is_active,
        rooms_count=rooms_count,
        active_rooms_count=active_rooms_count,
    )


class SqlAlchemyRoomTypeRepository(RoomTypeRepository):
    """Room types of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, *, include_inactive: bool) -> list[RoomType]:
        conditions: list[ColumnElement[bool]] = (
            [] if include_inactive else [RoomTypeModel.is_active.is_(True)]
        )
        rows = await self._session.execute(
            select(RoomTypeModel, _ROOMS_COUNT, _ACTIVE_ROOMS_COUNT)
            .where(*conditions)
            .order_by(func.lower(RoomTypeModel.name), RoomTypeModel.id)
        )
        return [_to_room_type(row[0], row[1], row[2]) for row in rows]

    async def get_by_id(self, room_type_id: int) -> RoomType | None:
        row = (
            await self._session.execute(
                select(RoomTypeModel, _ROOMS_COUNT, _ACTIVE_ROOMS_COUNT).where(
                    RoomTypeModel.id == room_type_id
                )
            )
        ).one_or_none()
        return _to_room_type(row[0], row[1], row[2]) if row is not None else None

    async def add(self, values: RoomTypeValues) -> RoomType:
        model = RoomTypeModel(
            name=values.name,
            category=values.category,
            description=values.description,
            included_capacity=values.included_capacity,
            max_capacity=values.max_capacity,
            base_price=values.base_price,
            extra_person_price=values.extra_person_price,
            is_active=values.is_active,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        await self._session.refresh(model)
        return _to_room_type(model, rooms_count=0, active_rooms_count=0)  # no rooms yet

    async def update(self, room_type_id: int, values: RoomTypeValues) -> RoomType:
        try:
            await self._session.execute(
                update(RoomTypeModel)
                .where(RoomTypeModel.id == room_type_id)
                .values(
                    name=values.name,
                    category=values.category,
                    description=values.description,
                    included_capacity=values.included_capacity,
                    max_capacity=values.max_capacity,
                    base_price=values.base_price,
                    extra_person_price=values.extra_person_price,
                    is_active=values.is_active,
                )
            )
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        updated = await self.get_by_id(room_type_id)
        if updated is None:  # the caller loaded the room type in this same transaction
            raise LookupError(f"Room type {room_type_id} disappeared during its update")
        return updated

    @staticmethod
    def _raise_if_duplicate_name(error: IntegrityError) -> None:
        if ROOM_TYPE_NAME_UNIQUE_INDEX_NAME in str(error.orig):
            raise DuplicateNameError from error
