from dataclasses import dataclass

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cleaning import (
    TASK_TAKEN_CODE,
    TASK_TAKEN_MESSAGE,
    CleaningTaskCard,
    TaskTaking,
    ensure_task_can_be_taken,
)
from backend.domain.enums import CleaningTaskStatus
from backend.domain.errors import ConflictError
from backend.domain.ports import AuditLog, CleaningTaskReader, CleaningTaskRepository, Clock
from backend.domain.realtime import RealtimeEvent


@dataclass(frozen=True, slots=True)
class TakeCleaningTaskCommand:
    hotel_id: int
    task_id: int
    user_id: int
    user_location_id: int | None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class TakenCleaningTask:
    task: CleaningTaskCard
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class TakeCleaningTask:
    """A housekeeping employee takes a `pending` task of their own location (HU-26).

    In the transaction of the request, in this order:
    1. the task is locked (`FOR UPDATE`, the lock of the assignment of HU-25): two employees taking it at
       once, or reception assigning it meanwhile, go one after the other;
    2. 404 if the room is of another location; 409 `task_taken` unless the task is still `pending` and nobody has it;
    3. a conditional `UPDATE ... WHERE status = 'pending' AND assigned_to IS NULL` makes it `assigned` to the
       employee, with `assigned_by` empty (reception shows «La tomó el empleado») and `assigned_at` now.
       If it changed no row the answer is the same 409;
    4. the audit log records `cleaning_task_taken`.
    The `cleaning_task.changed` event is returned and the API publishes it in the same transaction (delivered on commit).
    """

    def __init__(
        self,
        tasks: CleaningTaskRepository,
        reader: CleaningTaskReader,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._tasks = tasks
        self._reader = reader
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: TakeCleaningTaskCommand) -> TakenCleaningTask:
        task = require_found(
            "cleaning_task", await self._tasks.lock_for_assignment(command.task_id)
        )
        ensure_task_can_be_taken(task, command.user_location_id)
        if not await self._tasks.take(TaskTaking(task.id, command.user_id, self._clock.now())):
            raise ConflictError(TASK_TAKEN_CODE, TASK_TAKEN_MESSAGE)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="cleaning_task_taken",
                entity_type="cleaning_task",
                entity_id=task.id,
                old_values={"status": task.status, "assigned_to": None},
                new_values={
                    "status": CleaningTaskStatus.ASSIGNED,
                    "assigned_to": command.user_id,
                    "assigned_by": None,
                    "room_id": task.room_id,
                },
                ip_address=command.ip_address,
            )
        )
        event = RealtimeEvent.cleaning_task_changed(
            command.hotel_id,
            task.id,
            task.room_id,
            CleaningTaskStatus.ASSIGNED,
            (task.location_id,),
        )
        card = require_found("cleaning_task", await self._reader.get_task(task.id))
        return TakenCleaningTask(card, (event,))
