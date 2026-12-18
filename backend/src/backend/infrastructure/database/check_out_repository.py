from collections.abc import Sequence

from sqlalchemy import Row, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import text

from backend.domain.enums import CleaningTaskStatus, ReservationStatus, RoomStatus
from backend.domain.ports import CheckOutRepository
from backend.domain.reservations import CheckOutRecord, CheckOutResult
from backend.infrastructure.database.models import (
    CleaningTaskModel,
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
        new_task_room_ids = await self._open_cleaning_tasks(stay_rooms)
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
        return CheckOutResult(dirty_room_ids=room_ids, new_task_room_ids=new_task_room_ids)

    async def _open_cleaning_tasks(
        self, stay_rooms: Sequence[Row[tuple[int, int]]]
    ) -> tuple[int, ...]:
        """One `pending` task per room, unless the room already has an open one (the index allows a single one)."""
        if not stay_rooms:
            return ()
        created = await self._session.scalars(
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
            .returning(CleaningTaskModel.room_id)
        )
        return tuple(sorted(created.all()))
