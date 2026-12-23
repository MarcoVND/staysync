from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import MaintenanceReportReader
from backend.domain.room_board import OPEN_MAINTENANCE_STATUSES
from backend.infrastructure.database.models import MaintenanceReportModel


class SqlAlchemyMaintenanceReportReader(MaintenanceReportReader):
    """Read only; row-level security scopes it to the hotel. The open statuses are the ones of the room board."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def has_open_blocking_report(self, room_id: int) -> bool:
        return bool(
            await self._session.scalar(
                select(
                    exists().where(
                        MaintenanceReportModel.room_id == room_id,
                        MaintenanceReportModel.blocks_room.is_(True),
                        MaintenanceReportModel.status.in_(OPEN_MAINTENANCE_STATUSES),
                    )
                )
            )
        )

    async def find_photo_path(self, report_id: int) -> str | None:
        return await self._session.scalar(
            select(MaintenanceReportModel.photo_path).where(MaintenanceReportModel.id == report_id)
        )
