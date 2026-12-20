"""Assigning cleaning tasks to the housekeeping staff of the room's location (HU-25)."""

from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import CleaningTaskStatus
from backend.domain.errors import ConflictError, FieldValidationError
from backend.domain.room_board import OPEN_CLEANING_STATUSES
from backend.domain.users import User, UserRole

# Only these tasks can be given to somebody: a `pending` one is assigned, an `assigned` one is reassigned.
# DECISION: an `in_progress` task is NOT reassignable. The employee already started cleaning the room
# (HU-27 sets `started_at`), so changing the person would leave their work and their hours on somebody
# else's name. Receptionists wait for the task to finish or ask the employee to stop it.
ASSIGNABLE_STATUSES = (CleaningTaskStatus.PENDING, CleaningTaskStatus.ASSIGNED)
# The statuses that show on the cleaning screen all day: the work still to do.
OPEN_STATUSES = OPEN_CLEANING_STATUSES
# The only one that shows once it is over, and only on the day it finished.
FINISHED_STATUS = CleaningTaskStatus.DONE

NOT_ASSIGNABLE_CODE = "cleaning_task_not_assignable"
_NOT_ASSIGNABLE_MESSAGES: dict[CleaningTaskStatus, str] = {
    CleaningTaskStatus.IN_PROGRESS: (
        "La habitación ya se está limpiando, no se puede reasignar la tarea."
    ),
    CleaningTaskStatus.DONE: "La tarea ya está terminada, no se puede asignar.",
    CleaningTaskStatus.CANCELLED: "La tarea está cancelada, no se puede asignar.",
}

ASSIGNEE_FIELD = "user_id"
NOT_HOUSEKEEPING_MESSAGE = "Solo se puede asignar la tarea a personal de limpieza."
INACTIVE_ASSIGNEE_MESSAGE = "El empleado está inactivo y no puede recibir tareas."
OTHER_LOCATION_MESSAGE = "El empleado no pertenece a la locación de la habitación."
UNKNOWN_ASSIGNEE_MESSAGE = "El empleado no existe."


@dataclass(frozen=True, slots=True)
class TaskToAssign:
    """The task locked for the assignment: what the rules need to decide."""

    id: int
    status: CleaningTaskStatus
    assigned_to: int | None
    room_id: int
    room_code: str
    location_id: int
    location_name: str


@dataclass(frozen=True, slots=True)
class Assignment:
    """Who gives the task to whom, and when."""

    task_id: int
    assigned_to: int
    assigned_by: int
    assigned_at: datetime


def ensure_task_is_assignable(status: CleaningTaskStatus) -> None:
    """409 unless the task is `pending` or `assigned`."""
    if status in ASSIGNABLE_STATUSES:
        return
    raise ConflictError(NOT_ASSIGNABLE_CODE, _NOT_ASSIGNABLE_MESSAGES[status])


def ensure_assignee_can_clean(assignee: User | None, location_id: int) -> None:
    """422 unless the assignee is an active housekeeping employee of the room's location."""
    if assignee is None:
        raise FieldValidationError(ASSIGNEE_FIELD, UNKNOWN_ASSIGNEE_MESSAGE)
    if assignee.role is not UserRole.HOUSEKEEPING:
        raise FieldValidationError(ASSIGNEE_FIELD, NOT_HOUSEKEEPING_MESSAGE)
    if not assignee.is_active:
        raise FieldValidationError(ASSIGNEE_FIELD, INACTIVE_ASSIGNEE_MESSAGE)
    if assignee.location_id != location_id:
        raise FieldValidationError(ASSIGNEE_FIELD, OTHER_LOCATION_MESSAGE)


def is_already_assigned_to(task: TaskToAssign, user_id: int) -> bool:
    """Asking again for the person who already has the task changes nothing (no new notice, no new record)."""
    return task.status is CleaningTaskStatus.ASSIGNED and task.assigned_to == user_id
