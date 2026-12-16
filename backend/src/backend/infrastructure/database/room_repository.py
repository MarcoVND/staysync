from datetime import date

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import DuplicateRoomCodeError
from backend.domain.ports import RoomRepository
from backend.domain.rooms import (
    ALIVE_RESERVATION_STATUSES,
    BlockingReservation,
    Room,
    RoomFilters,
    RoomLocationSummary,
    RoomTypeSummary,
    RoomValues,
)
from backend.infrastructure.database.models import (
    LocationModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
    RoomTypeModel,
)

ROOM_CODE_UNIQUE_INDEX_NAME = "rooms_code_lower_uq"

_ROOM_WITH_REFERENCES = (
    select(RoomModel, LocationModel.name, RoomTypeModel.name, RoomTypeModel.category)
    .join(LocationModel, LocationModel.id == RoomModel.location_id)
    .join(RoomTypeModel, RoomTypeModel.id == RoomModel.room_type_id)
)
# Locations by name, then rooms by code: the shorter code first so «9» comes before «10».
_ORDER = (
    func.lower(LocationModel.name),
    func.length(RoomModel.code),
    func.lower(RoomModel.code),
    RoomModel.id,
)


def _to_room(row: tuple) -> Room:  # type: ignore[type-arg]
    model, location_name, room_type_name, room_type_category = row
    return Room(
        id=model.id,
        code=model.code,
        location=RoomLocationSummary(id=model.location_id, name=location_name),
        room_type=RoomTypeSummary(
            id=model.room_type_id, name=room_type_name, category=room_type_category
        ),
        status=model.status,
        is_active=model.is_active,
        notes=model.notes,
    )


class SqlAlchemyRoomRepository(RoomRepository):
    """Rooms of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, filters: RoomFilters) -> list[Room]:
        conditions: list[ColumnElement[bool]] = []
        if not filters.include_inactive:
            conditions.append(RoomModel.is_active.is_(True))
        if filters.location_id is not None:
            conditions.append(RoomModel.location_id == filters.location_id)
        if filters.room_type_id is not None:
            conditions.append(RoomModel.room_type_id == filters.room_type_id)
        if filters.status is not None:
            conditions.append(RoomModel.status == filters.status)
        rows = await self._session.execute(
            _ROOM_WITH_REFERENCES.where(*conditions).order_by(*_ORDER)
        )
        return [_to_room(tuple(row)) for row in rows]

    async def list_operable(self, location_id: int | None = None) -> list[Room]:
        return await self.list_all(RoomFilters(location_id=location_id, include_inactive=False))

    async def get_by_id(self, room_id: int) -> Room | None:
        row = (
            await self._session.execute(_ROOM_WITH_REFERENCES.where(RoomModel.id == room_id))
        ).one_or_none()
        return _to_room(tuple(row)) if row is not None else None

    async def add(self, values: RoomValues) -> Room:
        model = RoomModel(
            code=values.code,
            location_id=values.location_id,
            room_type_id=values.room_type_id,
            notes=values.notes,
            is_active=values.is_active,
        )  # `status` takes the database default: `available`
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            self._raise_if_duplicate_code(error)
            raise
        return await self._reload(model.id)

    async def update(self, room_id: int, values: RoomValues) -> Room:
        try:
            await self._session.execute(
                update(RoomModel)
                .where(RoomModel.id == room_id)
                .values(
                    code=values.code,
                    location_id=values.location_id,
                    room_type_id=values.room_type_id,
                    notes=values.notes,
                    is_active=values.is_active,
                )
            )
        except IntegrityError as error:
            self._raise_if_duplicate_code(error)
            raise
        return await self._reload(room_id)

    async def list_reservations_holding(
        self, room_id: int, from_date: date
    ) -> list[BlockingReservation]:
        rows = await self._session.execute(
            select(ReservationModel.id, ReservationModel.folio)
            .join(ReservationRoomModel, ReservationRoomModel.reservation_id == ReservationModel.id)
            .where(
                ReservationRoomModel.room_id == room_id,
                ReservationRoomModel.released_at.is_(None),
                ReservationRoomModel.check_out_date > from_date,
                ReservationModel.status.in_(ALIVE_RESERVATION_STATUSES),
            )
            .distinct()
            .order_by(ReservationModel.folio, ReservationModel.id)
        )
        return [BlockingReservation(id=row.id, folio=row.folio) for row in rows]

    async def _reload(self, room_id: int) -> Room:
        room = await self.get_by_id(room_id)
        if room is None:  # the caller wrote the room in this same transaction
            raise LookupError(f"Room {room_id} disappeared during its write")
        return room

    @staticmethod
    def _raise_if_duplicate_code(error: IntegrityError) -> None:
        if ROOM_CODE_UNIQUE_INDEX_NAME in str(error.orig):
            raise DuplicateRoomCodeError from error
