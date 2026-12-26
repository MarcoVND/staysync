from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.cleaning import CleaningFinish, CleaningStart, TaskInProgress
from backend.domain.enums import CleaningTaskStatus, RoomStatus
from backend.domain.ports import CleaningProgressRepository
from backend.infrastructure.database.models import CleaningTaskModel, RoomModel


class SqlAlchemyCleaningProgressRepository(CleaningProgressRepository):
    """Task and room change in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_for_progress(self, task_id: int) -> TaskInProgress | None:
        row = (
            await self._session.execute(
                select(
                    CleaningTaskModel.id,
                    CleaningTaskModel.status,
                    CleaningTaskModel.assigned_to,
                    CleaningTaskModel.started_at,
                    CleaningTaskModel.room_id,
                    RoomModel.code.label("room_code"),
                    RoomModel.status.label("room_status"),
                    RoomModel.location_id,
                )
                .join(RoomModel, RoomModel.id == CleaningTaskModel.room_id)
                .where(CleaningTaskModel.id == task_id)
                # The task (the lock of the assignment) and its room (the lock of the maintenance reports):
                # a failure reported meanwhile is seen before deciding the status of the room (HU-28).
                .with_for_update(of=(CleaningTaskModel, RoomModel), key_share=True)
            )
        ).one_or_none()
        if row is None:
            return None
        return TaskInProgress(
            id=row.id,
            status=row.status,
            assigned_to=row.assigned_to,
            started_at=row.started_at,
            room_id=row.room_id,
            room_code=row.room_code,
            room_status=row.room_status,
            location_id=row.location_id,
        )

    async def start(self, start: CleaningStart) -> bool:
        changed = await self._move_task(
            start.task_id,
            start.user_id,
            from_status=CleaningTaskStatus.ASSIGNED,
            status=CleaningTaskStatus.IN_PROGRESS,
            started_at=start.started_at,
        )
        if changed:
            await self._set_room_status(start.room_id, start.room_status)
        return changed

    async def finish(self, finish: CleaningFinish) -> bool:
        changed = await self._move_task(
            finish.task_id,
            finish.user_id,
            from_status=CleaningTaskStatus.IN_PROGRESS,
            status=CleaningTaskStatus.DONE,
            finished_at=finish.finished_at,
        )
        if changed:
            await self._set_room_status(finish.room_id, finish.room_status)
        return changed

    async def _move_task(
        self,
        task_id: int,
        user_id: int,
        *,
        from_status: CleaningTaskStatus,
        **values: object,
    ) -> bool:
        result = await self._session.execute(
            update(CleaningTaskModel)
            .where(
                CleaningTaskModel.id == task_id,
                CleaningTaskModel.status == from_status,
                CleaningTaskModel.assigned_to == user_id,
            )
            .values(**values)
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]

    async def _set_room_status(self, room_id: int, status: RoomStatus) -> None:
        await self._session.execute(
            update(RoomModel).where(RoomModel.id == room_id).values(status=status)
        )
