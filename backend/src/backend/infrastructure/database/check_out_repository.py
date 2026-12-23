from collections.abc import Sequence

from sqlalchemy import Row, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text

from backend.domain.enums import CleaningTaskStatus, ReservationStatus, RoomStatus
from backend.domain.ports import CheckOutRepository
from backend.domain.reservations import CheckOutRecord, CheckOutResult, OpenedCleaningTask
from backend.infrastructure.database.models import (
    CleaningTaskModel,
    LocationModel,
    ReservationModel,
    ReservationRoomModel,
    ReservationStatusHistoryModel,
    RoomModel,
)

# The predicate of the partial unique index `cleaning_tasks_one_open_per_room`.
OPEN_CLEANING_TASK = text("status IN ('pending', 'assigned', 'in_progress')")


class SqlAlchemyCheckOutRepository(CheckOutRepository):
    """The check-out in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def check_out(self, record: CheckOutRecord) -> CheckOutResult:
        await self._session.execute(
            update(ReservationModel)
            .where(ReservationModel.id == record.reservation_id)
            .values(status=ReservationStatus.COMPLETED, actual_check_out_at=record.checked_out_at)
        )
        stay_rooms = (
            await self._session.execute(
                select(ReservationRoomModel.id, ReservationRoomModel.room_id)
                .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
                .where(
                    ReservationRoomModel.reservation_id == record.reservation_id,
                    ReservationRoomModel.released_at.is_(None),
                    RoomModel.status != RoomStatus.OUT_OF_SERVICE,
                )
                .order_by(ReservationRoomModel.room_id)
            )
        ).all()
        room_ids = tuple(room_id for _, room_id in stay_rooms)
        await self._session.execute(
            update(RoomModel).where(RoomModel.id.in_(room_ids)).values(status=RoomStatus.DIRTY)
        )
        new_tasks = await self._open_cleaning_tasks(stay_rooms)
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=record.reservation_id,
                from_status=ReservationStatus.IN_HOUSE,
                to_status=ReservationStatus.COMPLETED,
                changed_by=record.changed_by,
                changed_at=record.changed_at,
            )
        )
        await self._session.flush()
        return CheckOutResult(dirty_room_ids=room_ids, new_tasks=new_tasks)

    async def _open_cleaning_tasks(
        self, stay_rooms: Sequence[Row[tuple[int, int]]]
    ) -> tuple[OpenedCleaningTask, ...]:
        """One `pending` task per room, unless the room already has an open one (the index allows a single one)."""
        if not stay_rooms:
            return ()
        created = await self._session.execute(
            insert(CleaningTaskModel)
            .values(
                [
                    {
                        "room_id": room_id,
                        "reservation_room_id": reservation_room_id,
                        "status": CleaningTaskStatus.PENDING,
                    }
                    for reservation_room_id, room_id in stay_rooms
                ]
            )
            .on_conflict_do_nothing(index_elements=["room_id"], index_where=OPEN_CLEANING_TASK)
            .returning(CleaningTaskModel.id, CleaningTaskModel.room_id)
        )
        task_ids = {task_id: room_id for task_id, room_id in created.all()}
        if not task_ids:
            return ()
        rooms = (
            await self._session.execute(
                select(RoomModel.id, RoomModel.code, RoomModel.location_id, LocationModel.name)
                .join(LocationModel, LocationModel.id == RoomModel.location_id)
                .where(RoomModel.id.in_(task_ids.values()))
            )
        ).all()
        room_by_id = {room.id: room for room in rooms}
        return tuple(
            sorted(
                (
                    OpenedCleaningTask(
                        task_id,
                        room_id,
                        room_by_id[room_id].code,
                        room_by_id[room_id].location_id,
                        room_by_id[room_id].name,
                    )
                    for task_id, room_id in task_ids.items()
                ),
                key=lambda task: task.room_id,
            )
        )
