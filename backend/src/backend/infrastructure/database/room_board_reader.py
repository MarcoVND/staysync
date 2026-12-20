from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Row, Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.ports import RoomBoardReader
from backend.domain.room_board import (
    MAINTENANCE_REPORTS_PER_ROOM,
    OPEN_CLEANING_STATUSES,
    OPEN_MAINTENANCE_STATUSES,
    BoardAssignee,
    BoardCleaningTask,
    BoardMaintenance,
    BoardMaintenanceReport,
    BoardRoom,
    BoardRoomType,
    BoardStay,
    RoomBoardFilters,
    next_arrival_applies,
)
from backend.domain.rooms import RoomLocationSummary
from backend.infrastructure.database.models import (
    CleaningTaskModel,
    GuestModel,
    LocationModel,
    MaintenanceReportModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
    RoomTypeModel,
    UserModel,
)

_NO_MAINTENANCE = BoardMaintenance(count=0, reports=())


class SqlAlchemyRoomBoardReader(RoomBoardReader):
    """The board in the transaction of the request; row-level security does the filtering by hotel.

    Five queries whatever the number of rooms: the rooms, then the guests, the next arrivals, the
    cleaning tasks and the maintenance reports of ALL of them at once (never one query per room).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_board(self, filters: RoomBoardFilters, today: date) -> Sequence[BoardRoom]:
        rooms = await self._rooms(filters)
        if not rooms:
            return []
        occupied_ids = [room.id for room in rooms if room.status is RoomStatus.OCCUPIED]
        waiting_ids = [room.id for room in rooms if next_arrival_applies(room.status)]
        room_ids = [room.id for room in rooms]
        current_stays = await self._current_stays(occupied_ids)
        next_arrivals = await self._next_arrivals(waiting_ids, today)
        tasks = await self._open_cleaning_tasks(room_ids)
        maintenance = await self._open_maintenance(room_ids)
        return [
            BoardRoom(
                id=room.id,
                code=room.code,
                room_type=BoardRoomType(id=room.room_type_id, name=room.room_type_name),
                location=RoomLocationSummary(id=room.location_id, name=room.location_name),
                status=room.status,
                current_stay=current_stays.get(room.id),
                next_arrival=next_arrivals.get(room.id),
                cleaning_task=tasks.get(room.id),
                maintenance=maintenance.get(room.id, _NO_MAINTENANCE),
            )
            for room in rooms
        ]

    async def _rooms(self, filters: RoomBoardFilters) -> Sequence[Row[Any]]:
        conditions: list[ColumnElement[bool]] = [RoomModel.is_active.is_(True)]
        if filters.location_id is not None:
            conditions.append(RoomModel.location_id == filters.location_id)
        if filters.status is not None:
            conditions.append(RoomModel.status == filters.status)
        query = (
            select(
                RoomModel.id,
                RoomModel.code,
                RoomModel.status,
                RoomModel.location_id,
                LocationModel.name.label("location_name"),
                RoomModel.room_type_id,
                RoomTypeModel.name.label("room_type_name"),
            )
            .join(LocationModel, LocationModel.id == RoomModel.location_id)
            .join(RoomTypeModel, RoomTypeModel.id == RoomModel.room_type_id)
            .where(*conditions)
            # Locations by name, then rooms by code: the shorter code first so «9» comes before «10».
            .order_by(
                func.lower(LocationModel.name),
                func.length(RoomModel.code),
                func.lower(RoomModel.code),
                RoomModel.id,
            )
        )
        return (await self._session.execute(query)).all()

    def _stays_query(self, room_ids: list[int], *conditions: ColumnElement[bool]) -> Select[Any]:
        return (
            select(
                ReservationRoomModel.room_id,
                ReservationModel.id.label("reservation_id"),
                ReservationModel.folio,
                GuestModel.full_name.label("guest_name"),
                ReservationRoomModel.check_in_date,
                ReservationRoomModel.check_out_date,
            )
            .join(ReservationModel, ReservationModel.id == ReservationRoomModel.reservation_id)
            .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
            .where(
                ReservationRoomModel.room_id.in_(room_ids),
                ReservationRoomModel.released_at.is_(None),
                *conditions,
            )
            # DISTINCT ON keeps the first row of each room: the earliest stay.
            .distinct(ReservationRoomModel.room_id)
            .order_by(
                ReservationRoomModel.room_id,
                ReservationRoomModel.check_in_date,
                ReservationModel.id,
            )
        )

    async def _current_stays(self, room_ids: list[int]) -> dict[int, BoardStay]:
        if not room_ids:
            return {}
        query = self._stays_query(room_ids, ReservationModel.status == ReservationStatus.IN_HOUSE)
        return await self._stays(query)

    async def _next_arrivals(self, room_ids: list[int], today: date) -> dict[int, BoardStay]:
        if not room_ids:
            return {}
        query = self._stays_query(
            room_ids,
            ReservationModel.status == ReservationStatus.CONFIRMED,
            # Still to come, or late (no check-in yet) with nights left.
            ReservationRoomModel.check_out_date > today,
        )
        return await self._stays(query)

    async def _stays(self, query: Select[Any]) -> dict[int, BoardStay]:
        return {
            row.room_id: BoardStay(
                reservation_id=row.reservation_id,
                folio=row.folio,
                guest_name=row.guest_name,
                check_in_date=row.check_in_date,
                check_out_date=row.check_out_date,
            )
            for row in await self._session.execute(query)
        }

    async def _open_cleaning_tasks(self, room_ids: list[int]) -> dict[int, BoardCleaningTask]:
        rows = await self._session.execute(
            select(
                CleaningTaskModel.id,
                CleaningTaskModel.room_id,
                CleaningTaskModel.status,
                CleaningTaskModel.assigned_to,
                UserModel.full_name.label("assignee_name"),
            )
            .outerjoin(UserModel, UserModel.id == CleaningTaskModel.assigned_to)
            .where(
                CleaningTaskModel.room_id.in_(room_ids),
                CleaningTaskModel.status.in_(OPEN_CLEANING_STATUSES),
            )
        )
        return {
            row.room_id: BoardCleaningTask(
                id=row.id,
                status=row.status,
                assignee=(
                    BoardAssignee(id=row.assigned_to, full_name=row.assignee_name)
                    if row.assigned_to is not None
                    else None
                ),
            )
            for row in rows
        }

    async def _open_maintenance(self, room_ids: list[int]) -> dict[int, BoardMaintenance]:
        """The count of open reports of each room and its latest few, in one query (window functions)."""
        ranked = (
            select(
                MaintenanceReportModel.id,
                MaintenanceReportModel.room_id,
                MaintenanceReportModel.description,
                MaintenanceReportModel.status,
                MaintenanceReportModel.blocks_room,
                MaintenanceReportModel.created_at,
                func.count().over(partition_by=MaintenanceReportModel.room_id).label("open_count"),
                func.row_number()
                .over(
                    partition_by=MaintenanceReportModel.room_id,
                    order_by=(
                        MaintenanceReportModel.created_at.desc(),
                        MaintenanceReportModel.id.desc(),
                    ),
                )
                .label("position"),
            )
            .where(
                MaintenanceReportModel.room_id.in_(room_ids),
                MaintenanceReportModel.status.in_(OPEN_MAINTENANCE_STATUSES),
            )
            .subquery()
        )
        rows = await self._session.execute(
            select(ranked)
            .where(ranked.c.position <= MAINTENANCE_REPORTS_PER_ROOM)
            .order_by(ranked.c.room_id, ranked.c.position)
        )
        reports: dict[int, list[BoardMaintenanceReport]] = {}
        counts: dict[int, int] = {}
        for row in rows:
            counts[row.room_id] = row.open_count
            reports.setdefault(row.room_id, []).append(
                BoardMaintenanceReport(
                    id=row.id,
                    description=row.description,
                    status=row.status,
                    blocks_room=row.blocks_room,
                    created_at=row.created_at,
                )
            )
        return {
            room_id: BoardMaintenance(count=counts[room_id], reports=tuple(items))
            for room_id, items in reports.items()
        }


__all__ = ["SqlAlchemyRoomBoardReader"]
