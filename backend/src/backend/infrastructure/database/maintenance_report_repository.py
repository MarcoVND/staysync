from sqlalchemy import ColumnElement, Row, Select, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from backend.domain.cleaning import OPEN_STATUSES
from backend.domain.enums import MaintenanceStatus, ReservationStatus, RoomStatus
from backend.domain.maintenance import (
    MaintenancePerson,
    MaintenanceReport,
    MaintenanceReportFilters,
    MaintenanceRoom,
    NewMaintenanceReport,
    ReportClosing,
    ReportToFollowUp,
    RoomActivity,
)
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import MaintenanceReportCatalog, MaintenanceReportRepository
from backend.infrastructure.database.models import (
    CleaningTaskModel,
    LocationModel,
    MaintenanceReportModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
    UserModel,
)

# The last one (who closed it) comes from an outer join: it is None while the report is not closed.
type _ReportColumns = tuple[MaintenanceReportModel, RoomModel, LocationModel, UserModel, UserModel]
_Closer = aliased(UserModel)


def _to_room(room: RoomModel, location_name: str) -> MaintenanceRoom:
    return MaintenanceRoom(
        id=room.id,
        code=room.code,
        location_id=room.location_id,
        location_name=location_name,
        status=room.status,
        is_active=room.is_active,
    )


def _to_report(row: Row[_ReportColumns]) -> MaintenanceReport:
    report, room, location, reporter, closer = row._tuple()
    return MaintenanceReport(
        id=report.id,
        room=_to_room(room, location.name),
        description=report.description,
        status=report.status,
        blocks_room=report.blocks_room,
        has_photo=report.photo_path is not None,
        reported_by=MaintenancePerson(reporter.id, reporter.full_name),
        created_at=report.created_at,
        resolution_notes=report.resolution_notes,
        closed_by=MaintenancePerson(closer.id, closer.full_name) if closer else None,
        closed_at=report.closed_at,
    )


class SqlAlchemyMaintenanceReportCatalog(MaintenanceReportCatalog):
    """Two queries whatever the number of reports: the count and the page with everything joined."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_page(
        self, filters: MaintenanceReportFilters, page_request: PageRequest
    ) -> Page[MaintenanceReport]:
        conditions: list[ColumnElement[bool]] = []
        if filters.statuses:
            conditions.append(MaintenanceReportModel.status.in_(filters.statuses))
        if filters.location_id is not None:
            conditions.append(RoomModel.location_id == filters.location_id)
        total = await self._session.scalar(
            select(func.count(MaintenanceReportModel.id))
            .join(RoomModel, RoomModel.id == MaintenanceReportModel.room_id)
            .where(*conditions)
        )
        rows = await self._session.execute(
            self._query()
            .where(*conditions)
            .order_by(MaintenanceReportModel.created_at.desc(), MaintenanceReportModel.id.desc())
            .limit(page_request.page_size)
            .offset(page_request.offset)
        )
        return Page(
            items=tuple(_to_report(row) for row in rows),
            total=total or 0,
            page=page_request.page,
            page_size=page_request.page_size,
        )

    async def get(self, report_id: int) -> MaintenanceReport | None:
        row = (
            await self._session.execute(self._query().where(MaintenanceReportModel.id == report_id))
        ).one_or_none()
        return _to_report(row) if row is not None else None

    @staticmethod
    def _query() -> Select[_ReportColumns]:
        return (
            select(MaintenanceReportModel, RoomModel, LocationModel, UserModel, _Closer)
            .join(RoomModel, RoomModel.id == MaintenanceReportModel.room_id)
            .join(LocationModel, LocationModel.id == RoomModel.location_id)
            .join(UserModel, UserModel.id == MaintenanceReportModel.reported_by)
            .outerjoin(_Closer, _Closer.id == MaintenanceReportModel.closed_by)
            # The same transaction has just changed the report and its room with plain updates.
            .execution_options(populate_existing=True)
        )


class SqlAlchemyMaintenanceReportRepository(MaintenanceReportRepository):
    """The reports in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_room(self, room_id: int) -> MaintenanceRoom | None:
        row = (
            await self._session.execute(
                select(RoomModel, LocationModel.name)
                .join(LocationModel, LocationModel.id == RoomModel.location_id)
                .where(RoomModel.id == room_id)
                # `key_share`: a reservation of the room can still be saved meanwhile.
                .with_for_update(of=RoomModel, key_share=True)
                .execution_options(populate_existing=True)
            )
        ).one_or_none()
        return _to_room(row[0], row[1]) if row is not None else None

    async def lock_report(self, report_id: int) -> ReportToFollowUp | None:
        room_id = await self._session.scalar(
            select(MaintenanceReportModel.room_id).where(MaintenanceReportModel.id == report_id)
        )
        if room_id is None:
            return None
        room = await self.lock_room(room_id)
        report = (
            await self._session.execute(
                select(MaintenanceReportModel.status, MaintenanceReportModel.blocks_room)
                .where(MaintenanceReportModel.id == report_id)
                .with_for_update()
            )
        ).one_or_none()
        if room is None or report is None:
            return None
        return ReportToFollowUp(report_id, report.status, report.blocks_room, room)

    async def add(self, report: NewMaintenanceReport) -> int:
        model = MaintenanceReportModel(
            room_id=report.room_id,
            reported_by=report.reported_by,
            description=report.description,
            photo_path=report.photo_path,
            blocks_room=report.blocks_room,
            status=MaintenanceStatus.OPEN,
            created_at=report.created_at,
        )
        self._session.add(model)
        await self._session.flush()
        return model.id

    async def start_repair(self, report_id: int) -> bool:
        result = await self._session.execute(
            update(MaintenanceReportModel)
            .where(
                MaintenanceReportModel.id == report_id,
                MaintenanceReportModel.status == MaintenanceStatus.OPEN,
            )
            .values(status=MaintenanceStatus.IN_PROGRESS)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    async def close(self, closing: ReportClosing) -> bool:
        result = await self._session.execute(
            update(MaintenanceReportModel)
            .where(
                MaintenanceReportModel.id == closing.report_id,
                MaintenanceReportModel.status != MaintenanceStatus.CLOSED,
            )
            .values(
                status=MaintenanceStatus.CLOSED,
                closed_by=closing.closed_by,
                closed_at=closing.closed_at,
                resolution_notes=closing.resolution_notes,
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    async def room_activity(self, room_id: int) -> RoomActivity:
        has_guest = await self._session.scalar(
            select(
                exists().where(
                    ReservationRoomModel.room_id == room_id,
                    ReservationRoomModel.released_at.is_(None),
                    ReservationModel.id == ReservationRoomModel.reservation_id,
                    ReservationModel.status == ReservationStatus.IN_HOUSE,
                )
            )
        )
        # One open task at most per room (`cleaning_tasks_one_open_per_room`).
        cleaning_status = await self._session.scalar(
            select(CleaningTaskModel.status).where(
                CleaningTaskModel.room_id == room_id, CleaningTaskModel.status.in_(OPEN_STATUSES)
            )
        )
        return RoomActivity(bool(has_guest), cleaning_status)

    async def set_room_status(self, room_id: int, status: RoomStatus) -> None:
        await self._session.execute(
            update(RoomModel).where(RoomModel.id == room_id).values(status=status)
        )
