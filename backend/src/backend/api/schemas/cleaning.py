from datetime import datetime

from pydantic import BaseModel

from backend.application.cleaning import ProgressedCleaningTask
from backend.domain.cleaning import (
    CleaningPerson,
    CleaningStaffMember,
    CleaningTaskCard,
)
from backend.domain.enums import CleaningTaskStatus, RoomStatus


class CleaningPersonResponse(BaseModel):
    id: int
    full_name: str

    @classmethod
    def from_person(cls, person: CleaningPerson) -> CleaningPersonResponse:
        return cls(id=person.id, full_name=person.full_name)


class CleaningRoomResponse(BaseModel):
    id: int
    code: str
    location_id: int
    location_name: str


class CleaningTaskResponse(BaseModel):
    """A card of the cleaning screen.

    `assigned_by` is null with an `assignee` when the employee took the task themselves.
    """

    id: int
    status: CleaningTaskStatus
    room: CleaningRoomResponse
    created_at: datetime
    assignee: CleaningPersonResponse | None
    assigned_by: CleaningPersonResponse | None
    assigned_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None

    @classmethod
    def from_card(cls, card: CleaningTaskCard) -> CleaningTaskResponse:
        return cls(
            id=card.id,
            status=card.status,
            room=CleaningRoomResponse(
                id=card.room_id,
                code=card.room_code,
                location_id=card.location_id,
                location_name=card.location_name,
            ),
            created_at=card.created_at,
            assignee=CleaningPersonResponse.from_person(card.assignee) if card.assignee else None,
            assigned_by=(
                CleaningPersonResponse.from_person(card.assigned_by) if card.assigned_by else None
            ),
            assigned_at=card.assigned_at,
            started_at=card.started_at,
            finished_at=card.finished_at,
        )


class CleaningProgressResponse(CleaningTaskResponse):
    """The task after starting or finishing it, with the status the room was left in (HU-27)."""

    room_status: RoomStatus

    @classmethod
    def from_progress(cls, progressed: ProgressedCleaningTask) -> CleaningProgressResponse:
        card = CleaningTaskResponse.from_card(progressed.task)
        return cls(**card.model_dump(), room_status=progressed.room_status)


class CleaningStaffResponse(BaseModel):
    id: int
    full_name: str
    open_tasks: int

    @classmethod
    def from_member(cls, member: CleaningStaffMember) -> CleaningStaffResponse:
        return cls(id=member.id, full_name=member.full_name, open_tasks=member.open_tasks)


class AssignCleaningTaskRequest(BaseModel):
    user_id: int
