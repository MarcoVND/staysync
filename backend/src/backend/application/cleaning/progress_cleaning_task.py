from dataclasses import dataclass

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cleaning import (
    INVALID_TRANSITION_CODE,
    CleaningFinish,
    CleaningStart,
    CleaningTaskCard,
    TaskInProgress,
    ensure_can_finish,
    ensure_can_start,
    ensure_task_belongs_to,
    finish_time,
    room_status_after_cleaning,
)
from backend.domain.enums import CleaningTaskStatus, RoomStatus
from backend.domain.errors import ConflictError
from backend.domain.ports import (
    AuditLog,
    CleaningProgressRepository,
    CleaningTaskReader,
    Clock,
    MaintenanceReportReader,
)
from backend.domain.realtime import RealtimeEvent


@dataclass(frozen=True, slots=True)
class CleaningProgressCommand:
    hotel_id: int
    task_id: int
    user_id: int
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class ProgressedCleaningTask:
    task: CleaningTaskCard
    room_status: RoomStatus
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class _CleaningProgress:
    """What starting and finishing share: the lock, the 404 for a task that is not theirs, the audit and the events."""

    def __init__(
        self,
        progress: CleaningProgressRepository,
        reader: CleaningTaskReader,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._progress = progress
        self._reader = reader
        self._audit_log = audit_log
        self._clock = clock

    async def _lock(self, command: CleaningProgressCommand) -> TaskInProgress:
        task = require_found(
            "cleaning_task", await self._progress.lock_for_progress(command.task_id)
        )
        ensure_task_belongs_to(task, command.user_id)
        return task

    async def _record(
        self,
        command: CleaningProgressCommand,
        task: TaskInProgress,
        *,
        action: str,
        new_status: CleaningTaskStatus,
        new_room_status: RoomStatus,
        times: dict[str, object],
    ) -> ProgressedCleaningTask:
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action=action,
                entity_type="cleaning_task",
                entity_id=task.id,
                old_values={"status": task.status, "room_status": task.room_status},
                new_values={
                    "status": new_status,
                    "room_status": new_room_status,
                    "room_id": task.room_id,
                    **times,
                },
                ip_address=command.ip_address,
            )
        )
        locations = (task.location_id,)
        events = (
            RealtimeEvent.room_status_changed(
                command.hotel_id, task.room_id, new_room_status, locations
            ),
            RealtimeEvent.cleaning_task_changed(
                command.hotel_id, task.id, task.room_id, new_status, locations
            ),
        )
        card = require_found("cleaning_task", await self._reader.get_task(task.id))
        return ProgressedCleaningTask(card, new_room_status, events)


class StartCleaningTask(_CleaningProgress):
    """The employee starts the cleaning of a task they have `assigned` (HU-27).

    In the transaction of the request: the task is locked, 404 if it is not theirs, 409
    `cleaning_task_invalid_transition` unless it is `assigned`; a conditional update makes it `in_progress`
    with `started_at` now and the room «En limpieza» (the same 409 if it changed nothing); the audit log
    records `cleaning_task_started`. The events (`room.status_changed`, `cleaning_task.changed`, for the
    location of the room) are returned and the API publishes them in the transaction (delivered on commit).
    """

    async def execute(self, command: CleaningProgressCommand) -> ProgressedCleaningTask:
        task = await self._lock(command)
        ensure_can_start(task.status)
        now = self._clock.now()
        if not await self._progress.start(
            CleaningStart(task.id, task.room_id, command.user_id, now)
        ):
            raise ConflictError(
                INVALID_TRANSITION_CODE, "La limpieza de esta habitación ya está iniciada."
            )
        return await self._record(
            command,
            task,
            action="cleaning_task_started",
            new_status=CleaningTaskStatus.IN_PROGRESS,
            new_room_status=RoomStatus.CLEANING,
            times={"started_at": now},
        )


class FinishCleaningTask(_CleaningProgress):
    """The employee finishes the cleaning of a task they have `in_progress` (HU-27).

    Like starting, but the task becomes `done` with `finished_at` now (never before `started_at`) and the room
    «Disponible», or «Fuera de servicio» if it has an open maintenance report with `blocks_room`.
    The audit log records `cleaning_task_finished`.
    """

    def __init__(
        self,
        progress: CleaningProgressRepository,
        reader: CleaningTaskReader,
        reports: MaintenanceReportReader,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        super().__init__(progress, reader, audit_log, clock)
        self._reports = reports

    async def execute(self, command: CleaningProgressCommand) -> ProgressedCleaningTask:
        task = await self._lock(command)
        ensure_can_finish(task.status)
        room_status = room_status_after_cleaning(
            await self._reports.has_open_blocking_report(task.room_id)
        )
        finished_at = finish_time(self._clock.now(), task.started_at)
        finish = CleaningFinish(task.id, task.room_id, command.user_id, finished_at, room_status)
        if not await self._progress.finish(finish):
            raise ConflictError(
                INVALID_TRANSITION_CODE, "La limpieza de esta habitación ya está terminada."
            )
        return await self._record(
            command,
            task,
            action="cleaning_task_finished",
            new_status=CleaningTaskStatus.DONE,
            new_room_status=room_status,
            times={"started_at": task.started_at, "finished_at": finished_at},
        )
