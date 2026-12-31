from dataclasses import dataclass

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cleaning import (
    Assignment,
    CleaningTaskCard,
    ensure_assignee_can_clean,
    ensure_task_is_assignable,
    is_already_assigned_to,
    task_assigned_notification,
)
from backend.domain.enums import CleaningTaskStatus
from backend.domain.ports import (
    AuditLog,
    CleaningTaskReader,
    CleaningTaskRepository,
    Clock,
    PushNotifier,
    StaffNotificationRepository,
    UserRepository,
)
from backend.domain.realtime import RealtimeEvent


@dataclass(frozen=True, slots=True)
class AssignCleaningTaskCommand:
    hotel_id: int
    task_id: int
    assignee_id: int
    assigned_by: int
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class AssignedCleaningTask:
    task: CleaningTaskCard
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class AssignCleaningTask:
    """Gives a cleaning task to an employee, or takes it from the one who has it (HU-25).

    In the transaction of the request, in this order:
    1. the task is locked (`FOR UPDATE`): two people assigning at once, or one assigning while the employee
       takes it, go one after the other and the second one decides with what the first one left;
    2. only `pending` (assign) and `assigned` (reassign) tasks: the others answer 409
       `cleaning_task_not_assignable`. An `in_progress` one is not reassignable on purpose: see `ASSIGNABLE_STATUSES`;
    3. the employee must be active housekeeping staff of the room's location, otherwise 422;
    4. `assigned_to`, `assigned_by` and `assigned_at` are saved and the status becomes `assigned`;
    5. the employee gets the in-app notice «Tarea asignada» and the push channel is told, and the audit log
       records `cleaning_task_assigned` or `cleaning_task_reassigned`.
    Asking again for the employee who already has the task changes nothing. The events are returned and the
    API publishes them in the same transaction (delivered on commit): `cleaning_task.changed`, and
    `notification.created` for the employee.
    """

    def __init__(
        self,
        tasks: CleaningTaskRepository,
        reader: CleaningTaskReader,
        users: UserRepository,
        notifications: StaffNotificationRepository,
        push: PushNotifier,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._tasks = tasks
        self._reader = reader
        self._users = users
        self._notifications = notifications
        self._push = push
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: AssignCleaningTaskCommand) -> AssignedCleaningTask:
        task = require_found(
            "cleaning_task", await self._tasks.lock_for_assignment(command.task_id)
        )
        if is_already_assigned_to(task, command.assignee_id):
            return AssignedCleaningTask(await self._card(task.id), ())
        ensure_task_is_assignable(task.status)
        ensure_assignee_can_clean(
            await self._users.get_by_id(command.assignee_id), task.location_id
        )

        await self._tasks.assign(
            Assignment(task.id, command.assignee_id, command.assigned_by, self._clock.now())
        )
        notification = await self._notifications.add(
            task_assigned_notification(
                command.assignee_id, task.id, task.room_id, task.room_code, task.location_name
            )
        )
        await self._push.send(notification)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.assigned_by),
                action=(
                    "cleaning_task_reassigned"
                    if task.status is CleaningTaskStatus.ASSIGNED
                    else "cleaning_task_assigned"
                ),
                entity_type="cleaning_task",
                entity_id=task.id,
                old_values={"status": task.status, "assigned_to": task.assigned_to},
                new_values={
                    "status": CleaningTaskStatus.ASSIGNED,
                    "assigned_to": command.assignee_id,
                    "assigned_by": command.assigned_by,
                    "room_id": task.room_id,
                },
                ip_address=command.ip_address,
            )
        )
        events = (
            RealtimeEvent.cleaning_task_changed(
                command.hotel_id,
                task.id,
                task.room_id,
                CleaningTaskStatus.ASSIGNED,
                (task.location_id,),
            ),
            RealtimeEvent.notification_created(
                command.hotel_id, notification.id, notification.user_id
            ),
        )
        return AssignedCleaningTask(await self._card(task.id), events)

    async def _card(self, task_id: int) -> CleaningTaskCard:
        return require_found("cleaning_task", await self._reader.get_task(task_id))
