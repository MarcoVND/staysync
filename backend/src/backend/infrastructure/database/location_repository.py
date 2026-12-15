from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.locations import Location
from backend.domain.ports import LocationRepository
from backend.infrastructure.database.models import LocationModel


class SqlAlchemyLocationRepository(LocationRepository):
    """Locations of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_active(self) -> list[Location]:
        rows = await self._session.execute(
            select(LocationModel.id, LocationModel.name)
            .where(LocationModel.is_active)
            .order_by(func.lower(LocationModel.name), LocationModel.id)
        )
        return [Location(id=row.id, name=row.name) for row in rows]

    async def get_active(self, location_id: int) -> Location | None:
        row = (
            await self._session.execute(
                select(LocationModel.id, LocationModel.name).where(
                    LocationModel.id == location_id, LocationModel.is_active
                )
            )
        ).one_or_none()
        return Location(id=row.id, name=row.name) if row is not None else None
