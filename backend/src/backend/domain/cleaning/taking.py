"""Taking a pending cleaning task of the employee's own location (HU-26)."""

from dataclasses import dataclass
from datetime import datetime

from backend.domain.cleaning.assignment import TaskToAssign
from backend.domain.enums import CleaningTaskStatus
from backend.domain.errors import ConflictError, ResourceNotFoundError

TASK_TAKEN_CODE = "task_taken"
TASK_TAKEN_MESSAGE = "Otra persona ya tomó esta habitación. Elige otra de la lista."


@dataclass(frozen=True, slots=True)
class TaskTaking:
    """Who takes the task and when. The task keeps no `assigned_by`: that is how «La tomó el empleado» is known."""

    task_id: int
    taken_by: int
    taken_at: datetime


def is_available_to_take(task: TaskToAssign) -> bool:
    """Only a `pending` task nobody has: the same condition the conditional UPDATE repeats in SQL."""
    return task.status is CleaningTaskStatus.PENDING and task.assigned_to is None


def ensure_task_can_be_taken(task: TaskToAssign, employee_location_id: int | None) -> None:
    """404 unless the room is in the employee's location, 409 `task_taken` unless the task is still available.

    DECISION: a task of another location answers 404, exactly like one that does not exist (or that belongs
    to another hotel), so an employee cannot tell which rooms exist elsewhere. An employee without
    location can take nothing.
    """
    if employee_location_id is None or task.location_id != employee_location_id:
        raise ResourceNotFoundError("cleaning_task")
    if not is_available_to_take(task):
        raise ConflictError(TASK_TAKEN_CODE, TASK_TAKEN_MESSAGE)
