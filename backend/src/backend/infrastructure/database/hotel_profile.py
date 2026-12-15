from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.hotels import HotelProfile
from backend.domain.ports import HotelProfileReader
from backend.infrastructure.database.models import HotelModel, HotelSettingsModel


class SqlAlchemyHotelProfileReader(HotelProfileReader):
    """The hotel of the transaction: `staysync_app` can only see its own row of `hotels` (RLS)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_current(self) -> HotelProfile | None:
        row = (
            await self._session.execute(
                select(
                    HotelModel.id, HotelModel.name, HotelModel.status, HotelSettingsModel.timezone
                ).join(HotelSettingsModel)
            )
        ).first()
        if row is None:
            return None
        return HotelProfile(id=row.id, name=row.name, timezone=row.timezone, status=row.status)
