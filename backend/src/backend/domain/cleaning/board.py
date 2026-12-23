"""What the cleaning screen of the front desk reads: the task cards and the staff to give them to."""

from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import CleaningTaskStatus


@dataclass(frozen=True, slots=True)
class CleaningPerson:
    id: int
    full_name: str


@dataclass(frozen=True, slots=True)
class CleaningTaskCard:
    """One card: the room, how long it waits, who has it, who gave it and the hours of the work.

    `assigned_by` is empty with an `assignee` when the employee took the task themselves (HU-26).
    """

    id: int
    status: CleaningTaskStatus
    room_id: int
    room_code: str
    location_id: int
    location_name: str
    created_at: datetime
    assignee: CleaningPerson | None
    assigned_by: CleaningPerson | None
    assigned_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None


@dataclass(frozen=True, slots=True)
class CleaningTaskFilters:
    location_id: int | None = None
    status: CleaningTaskStatus | None = None
    assignee_id: int | None = None


@dataclass(frozen=True, slots=True)
class CleaningStaffMember:
    """An active housekeeping employee with the tasks they have open (to share the work out)."""

    id: int
    full_name: str
    open_tasks: int
