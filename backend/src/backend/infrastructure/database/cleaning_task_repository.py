from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.cleaning import ASSIGNABLE_STATUSES, Assignment, TaskTaking, TaskToAssign
from backend.domain.enums import CleaningTaskStatus
from backend.domain.ports import CleaningTaskRepository
from backend.infrastructure.database.models import CleaningTaskModel, LocationModel, RoomModel


class SqlAlchemyCleaningTaskRepository(CleaningTaskRepository):
    """The assignment in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock_for_assignment(self, task_id: int) -> TaskToAssign | None:
        row = (
            await self._session.execute(
                select(
                    CleaningTaskModel.id,
                    CleaningTaskModel.status,
                    CleaningTaskModel.assigned_to,
                    CleaningTaskModel.room_id,
                    RoomModel.code.label("room_code"),
                    RoomModel.location_id,
                    LocationModel.name.label("location_name"),
                )
                .join(RoomModel, RoomModel.id == CleaningTaskModel.room_id)
                .join(LocationModel, LocationModel.id == RoomModel.location_id)
                .where(CleaningTaskModel.id == task_id)
                # Only the task row is locked: the room and the location are read as they are.
                .with_for_update(of=CleaningTaskModel)
            )
        ).one_or_none()
        if row is None:
            return None
        return TaskToAssign(
            id=row.id,
            status=row.status,
            assigned_to=row.assigned_to,
            room_id=row.room_id,
            room_code=row.room_code,
            location_id=row.location_id,
            location_name=row.location_name,
        )

    async def assign(self, assignment: Assignment) -> None:
        await self._session.execute(
            update(CleaningTaskModel)
            .where(
                CleaningTaskModel.id == assignment.task_id,
                # Belt and braces next to the row lock: never overwrite a task somebody already started.
                CleaningTaskModel.status.in_(ASSIGNABLE_STATUSES),
            )
            .values(
                status=CleaningTaskStatus.ASSIGNED,
                assigned_to=assignment.assigned_to,
                assigned_by=assignment.assigned_by,
                assigned_at=assignment.assigned_at,
            )
        )

    async def take(self, taking: TaskTaking) -> bool:
        result = await self._session.execute(
            update(CleaningTaskModel)
            .where(
                CleaningTaskModel.id == taking.task_id,
                CleaningTaskModel.status == CleaningTaskStatus.PENDING,
                CleaningTaskModel.assigned_to.is_(None),
            )
            .values(
                status=CleaningTaskStatus.ASSIGNED,
                assigned_to=taking.taken_by,
                assigned_by=None,
                assigned_at=taking.taken_at,
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]
