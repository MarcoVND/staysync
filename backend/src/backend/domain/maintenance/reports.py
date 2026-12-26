"""The maintenance reports: who reports a failure, how it is followed up and what it does to the room (HU-28)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from backend.domain.enums import CleaningTaskStatus, MaintenanceStatus, RoomStatus
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.users import UserRole

DESCRIPTION_FIELD = "description"
RESOLUTION_NOTES_FIELD = "resolution_notes"
ROOM_FIELD = "room_id"
# The columns are `text`: this keeps what is read on a phone short.
MAX_DESCRIPTION_LENGTH = 1000
MAX_RESOLUTION_NOTES_LENGTH = 1000

INACTIVE_ROOM_MESSAGE = "La habitación está desactivada, no se pueden reportar fallas en ella."

INVALID_REPORT_TRANSITION_CODE = "maintenance_report_invalid_transition"
_CLOSED_MESSAGE = "El reporte ya está cerrado."
_START_MESSAGES: Mapping[MaintenanceStatus, str] = {
    MaintenanceStatus.IN_PROGRESS: "El reporte ya está en proceso.",
    MaintenanceStatus.CLOSED: _CLOSED_MESSAGE,
}


@dataclass(frozen=True, slots=True)
class MaintenanceRoom:
    """The room of a report, with what the rules and the screens need."""

    id: int
    code: str
    location_id: int
    location_name: str
    status: RoomStatus
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class NewMaintenanceReport:
    room_id: int
    reported_by: int
    description: str
    photo_path: str | None
    blocks_room: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ReportToFollowUp:
    """The report locked with its room, to start or close it."""

    id: int
    status: MaintenanceStatus
    blocks_room: bool
    room: MaintenanceRoom


@dataclass(frozen=True, slots=True)
class ReportClosing:
    report_id: int
    closed_by: int
    closed_at: datetime
    resolution_notes: str


@dataclass(frozen=True, slots=True)
class RoomActivity:
    """What is going on in a room besides the repair: a guest in the house and its open cleaning task."""

    has_guest: bool
    cleaning_status: CleaningTaskStatus | None


@dataclass(frozen=True, slots=True)
class MaintenancePerson:
    id: int
    full_name: str


@dataclass(frozen=True, slots=True)
class MaintenanceReport:
    """A report as the list and the detail show it."""

    id: int
    room: MaintenanceRoom
    description: str
    status: MaintenanceStatus
    blocks_room: bool
    has_photo: bool
    reported_by: MaintenancePerson
    created_at: datetime
    resolution_notes: str | None
    closed_by: MaintenancePerson | None
    closed_at: datetime | None


@dataclass(frozen=True, slots=True)
class MaintenanceReportFilters:
    statuses: frozenset[MaintenanceStatus] = frozenset()  # empty: every status
    location_id: int | None = None


def _required_text(field: str, value: str, max_length: int, missing: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise FieldValidationError(field, missing)
    if len(cleaned) > max_length:
        raise FieldValidationError(field, f"Escribe como máximo {max_length} caracteres.")
    return cleaned


def validated_description(description: str) -> str:
    return _required_text(
        DESCRIPTION_FIELD, description, MAX_DESCRIPTION_LENGTH, "Describe la falla."
    )


def validated_resolution_notes(notes: str) -> str:
    return _required_text(
        RESOLUTION_NOTES_FIELD, notes, MAX_RESOLUTION_NOTES_LENGTH, "Escribe cómo se resolvió."
    )


def ensure_can_report_room(
    room: MaintenanceRoom, role: UserRole, user_location_id: int | None
) -> None:
    """404 if the cleaning staff reports a room of another location; 422 if the room is closed.

    The other location answers like a room that does not exist, the same criterion as the cleaning tasks.
    """
    if role is UserRole.HOUSEKEEPING and room.location_id != user_location_id:
        raise ResourceNotFoundError("room")
    if not room.is_active:
        raise FieldValidationError(ROOM_FIELD, INACTIVE_ROOM_MESSAGE)


def ensure_can_start_repair(status: MaintenanceStatus) -> None:
    """409 `maintenance_report_invalid_transition` unless the report is `open`."""
    if status is not MaintenanceStatus.OPEN:
        raise ConflictError(INVALID_REPORT_TRANSITION_CODE, _START_MESSAGES[status])


def ensure_can_close(status: MaintenanceStatus) -> None:
    """409 if it is already closed. An `open` report may be closed directly: many repairs take a minute."""
    if status is MaintenanceStatus.CLOSED:
        raise already_closed()


def already_closed() -> ConflictError:
    return ConflictError(INVALID_REPORT_TRANSITION_CODE, _CLOSED_MESSAGE)


def room_status_after_repair(activity: RoomActivity) -> RoomStatus:
    """The status a room recovers when nothing blocks it any more.

    DECISION: not always «Disponible». A room blocked while a guest was in it, or while it waited to be
    cleaned, goes back to what it really is, so a dirty room is never rented because its lamp was fixed.
    """
    if activity.has_guest:
        return RoomStatus.OCCUPIED
    if activity.cleaning_status is CleaningTaskStatus.IN_PROGRESS:
        return RoomStatus.CLEANING
    if activity.cleaning_status is not None:
        return RoomStatus.DIRTY
    return RoomStatus.AVAILABLE
