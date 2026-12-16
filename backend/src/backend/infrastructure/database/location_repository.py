from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import DuplicateNameError
from backend.domain.locations import Location, LocationValues
from backend.domain.ports import LocationRepository
from backend.domain.users import UserRole
from backend.infrastructure.database.models import LocationModel, RoomModel, UserModel

LOCATION_NAME_UNIQUE_INDEX_NAME = "locations_name_lower_uq"

# Rooms that count for the location: the active ones (a closed room does not appear in availability).
_ACTIVE_ROOMS_COUNT = (
    select(func.count(RoomModel.id))
    .where(RoomModel.location_id == LocationModel.id, RoomModel.is_active)
    .correlate(LocationModel)
    .scalar_subquery()
)


def _to_location(model: LocationModel, active_rooms_count: int) -> Location:
    return Location(
        id=model.id,
        name=model.name,
        address=model.address,
        is_active=model.is_active,
        active_rooms_count=active_rooms_count,
    )


class SqlAlchemyLocationRepository(LocationRepository):
    """Locations of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, *, include_inactive: bool) -> list[Location]:
        conditions: list[ColumnElement[bool]] = (
            [] if include_inactive else [LocationModel.is_active.is_(True)]
        )
        rows = await self._session.execute(
            select(LocationModel, _ACTIVE_ROOMS_COUNT)
            .where(*conditions)
            .order_by(func.lower(LocationModel.name), LocationModel.id)
        )
        return [_to_location(row[0], row[1]) for row in rows]

    async def get_by_id(self, location_id: int) -> Location | None:
        return await self._find(LocationModel.id == location_id)

    async def get_active(self, location_id: int) -> Location | None:
        return await self._find(LocationModel.id == location_id, LocationModel.is_active.is_(True))

    async def _find(self, *conditions: ColumnElement[bool]) -> Location | None:
        row = (
            await self._session.execute(
                select(LocationModel, _ACTIVE_ROOMS_COUNT).where(*conditions)
            )
        ).one_or_none()
        return _to_location(row[0], row[1]) if row is not None else None

    async def add(self, values: LocationValues) -> Location:
        model = LocationModel(name=values.name, address=values.address, is_active=values.is_active)
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        await self._session.refresh(model)
        return _to_location(model, active_rooms_count=0)  # a new location has no rooms yet

    async def update(self, location_id: int, values: LocationValues) -> Location:
        try:
            await self._session.execute(
                update(LocationModel)
                .where(LocationModel.id == location_id)
                .values(name=values.name, address=values.address, is_active=values.is_active)
            )
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        updated = await self.get_by_id(location_id)
        if updated is None:  # the caller loaded the location in this same transaction
            raise LookupError(f"Location {location_id} disappeared during its update")
        return updated

    async def count_active_housekeeping_users(self, location_id: int) -> int:
        return (
            await self._session.execute(
                select(func.count(UserModel.id)).where(
                    UserModel.location_id == location_id,
                    UserModel.role == UserRole.HOUSEKEEPING,
                    UserModel.is_active,
                )
            )
        ).scalar_one()

    @staticmethod
    def _raise_if_duplicate_name(error: IntegrityError) -> None:
        if LOCATION_NAME_UNIQUE_INDEX_NAME in str(error.orig):
            raise DuplicateNameError from error
