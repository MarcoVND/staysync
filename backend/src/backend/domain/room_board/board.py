"""The room status board of the front desk (HU-24): every active room with what is going on in it."""

from dataclasses import dataclass
from datetime import date, datetime

from backend.domain.enums import CleaningTaskStatus, MaintenanceStatus, RoomStatus
from backend.domain.rooms import RoomLocationSummary
from backend.domain.users import UserRole

# The side panel shows a short list: the full count always travels, the list is cut here.
MAINTENANCE_REPORTS_PER_ROOM = 3

# The cleaning tasks that still have work to do (one at most per room: `cleaning_tasks_one_open_per_room`).
OPEN_CLEANING_STATUSES = (
    CleaningTaskStatus.PENDING,
    CleaningTaskStatus.ASSIGNED,
    CleaningTaskStatus.IN_PROGRESS,
)
# The maintenance reports that are not closed yet.
OPEN_MAINTENANCE_STATUSES = (MaintenanceStatus.OPEN, MaintenanceStatus.IN_PROGRESS)


@dataclass(frozen=True, slots=True)
class BoardRoomType:
    id: int
    name: str


@dataclass(frozen=True, slots=True)
class BoardStay:
    """A reservation of the room: the guest in it now («En estancia») or the one that arrives next."""

    reservation_id: int
    folio: str
    guest_name: str
    check_in_date: date
    check_out_date: date


@dataclass(frozen=True, slots=True)
class BoardAssignee:
    id: int
    full_name: str


@dataclass(frozen=True, slots=True)
class BoardCleaningTask:
    id: int
    status: CleaningTaskStatus
    assignee: BoardAssignee | None


@dataclass(frozen=True, slots=True)
class BoardMaintenanceReport:
    id: int
    description: str
    status: MaintenanceStatus
    blocks_room: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class BoardMaintenance:
    """`count` is every open report of the room; `reports` only the latest few."""

    count: int
    reports: tuple[BoardMaintenanceReport, ...]


@dataclass(frozen=True, slots=True)
class BoardRoom:
    """One card of the board.

    `current_stay` only exists while the room is «Ocupada» and `next_arrival` only when it is not:
    the first answers «who is in it», the second «who comes next».
    """

    id: int
    code: str
    room_type: BoardRoomType
    location: RoomLocationSummary
    status: RoomStatus
    current_stay: BoardStay | None
    next_arrival: BoardStay | None
    cleaning_task: BoardCleaningTask | None
    maintenance: BoardMaintenance


@dataclass(frozen=True, slots=True)
class RoomBoardFilters:
    location_id: int | None = None
    status: RoomStatus | None = None


def scoped_filters(
    filters: RoomBoardFilters, role: UserRole, user_location_id: int | None
) -> RoomBoardFilters | None:
    """The filters the user is allowed to use, or `None` when nothing can be shown to them.

    The cleaning staff only sees their own location (the same rule as their realtime events): asking
    for another location shows nothing, and a cleaning user without location fails closed. The rest of
    the roles see every location.
    """
    if role is not UserRole.HOUSEKEEPING:
        return filters
    if user_location_id is None:
        return None
    if filters.location_id not in (None, user_location_id):
        return None
    return RoomBoardFilters(location_id=user_location_id, status=filters.status)


def next_arrival_applies(status: RoomStatus) -> bool:
    """A room that is not «Ocupada» is waiting for somebody: only then is the next arrival of interest."""
    return status is not RoomStatus.OCCUPIED
