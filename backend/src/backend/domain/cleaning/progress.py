"""The employee starts and finishes the cleaning of the room they were given (HU-27)."""

from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import CleaningTaskStatus, RoomStatus
from backend.domain.errors import ConflictError, ResourceNotFoundError

INVALID_TRANSITION_CODE = "cleaning_task_invalid_transition"
_START_MESSAGES: dict[CleaningTaskStatus, str] = {
    CleaningTaskStatus.PENDING: "Primero toma la habitación para poder iniciar la limpieza.",
    CleaningTaskStatus.IN_PROGRESS: "La limpieza de esta habitación ya está iniciada.",
    CleaningTaskStatus.DONE: "La limpieza de esta habitación ya está terminada.",
    CleaningTaskStatus.CANCELLED: "La tarea está cancelada, no se puede iniciar la limpieza.",
}
_FINISH_MESSAGES: dict[CleaningTaskStatus, str] = {
    CleaningTaskStatus.PENDING: "Primero toma la habitación para poder terminar la limpieza.",
    CleaningTaskStatus.ASSIGNED: "Inicia la limpieza antes de terminarla.",
    CleaningTaskStatus.DONE: "La limpieza de esta habitación ya está terminada.",
    CleaningTaskStatus.CANCELLED: "La tarea está cancelada, no se puede terminar la limpieza.",
}


@dataclass(frozen=True, slots=True)
class TaskInProgress:
    """The task locked to start or finish it: what the rules need to decide."""

    id: int
    status: CleaningTaskStatus
    assigned_to: int | None
    started_at: datetime | None
    room_id: int
    room_code: str
    room_status: RoomStatus
    location_id: int


@dataclass(frozen=True, slots=True)
class CleaningStart:
    """The employee starts: the task is `in_progress` and the room gets `room_status`."""

    task_id: int
    room_id: int
    user_id: int
    started_at: datetime
    room_status: RoomStatus = RoomStatus.CLEANING


@dataclass(frozen=True, slots=True)
class CleaningFinish:
    """The employee finishes: the task is `done` and the room gets `room_status`."""

    task_id: int
    room_id: int
    user_id: int
    finished_at: datetime
    room_status: RoomStatus


def ensure_task_belongs_to(task: TaskInProgress, user_id: int) -> None:
    """404 unless the task is the employee's.

    DECISION: somebody else's task answers 404, exactly like one that does not exist (or is of another hotel
    or location), the same criterion as «tomar» in HU-26: nobody can tell which tasks exist or who has them.
    """
    if task.assigned_to != user_id:
        raise ResourceNotFoundError("cleaning_task")


def ensure_can_start(status: CleaningTaskStatus) -> None:
    """409 `cleaning_task_invalid_transition` unless the task is `assigned`."""
    if status is not CleaningTaskStatus.ASSIGNED:
        raise ConflictError(INVALID_TRANSITION_CODE, _START_MESSAGES[status])


def ensure_can_finish(status: CleaningTaskStatus) -> None:
    """409 `cleaning_task_invalid_transition` unless the task is `in_progress`."""
    if status is not CleaningTaskStatus.IN_PROGRESS:
        raise ConflictError(INVALID_TRANSITION_CODE, _FINISH_MESSAGES[status])


def room_status_while_cleaning(has_blocking_report: bool) -> RoomStatus:
    """«En limpieza», unless an open maintenance report blocks the room.

    DECISION (HU-28): a blocked room stays «Fuera de servicio» while it is cleaned. «En limpieza» would
    offer it again in the availability until the cleaning ends.
    """
    return RoomStatus.OUT_OF_SERVICE if has_blocking_report else RoomStatus.CLEANING


def room_status_after_cleaning(has_blocking_report: bool) -> RoomStatus:
    """«Disponible», unless an open maintenance report blocks the room: then «Fuera de servicio»."""
    return RoomStatus.OUT_OF_SERVICE if has_blocking_report else RoomStatus.AVAILABLE


def finish_time(now: datetime, started_at: datetime | None) -> datetime:
    """`finished_at` is never before `started_at` (the clock of the server may step back)."""
    return max(now, started_at) if started_at is not None else now
