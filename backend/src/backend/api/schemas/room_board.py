from datetime import date, datetime

from pydantic import BaseModel

from backend.domain.enums import CleaningTaskStatus, MaintenanceStatus, RoomStatus
from backend.domain.room_board import (
    BoardAssignee,
    BoardCleaningTask,
    BoardMaintenance,
    BoardMaintenanceReport,
    BoardRoom,
    BoardStay,
)


class BoardRoomTypeResponse(BaseModel):
    id: int
    name: str


class BoardLocationResponse(BaseModel):
    id: int
    name: str


class BoardCurrentGuestResponse(BaseModel):
    """The guest in the room now: who, in which reservation and until when."""

    name: str
    reservation_id: int
    folio: str
    check_in_date: date
    check_out_date: date

    @classmethod
    def from_stay(cls, stay: BoardStay) -> BoardCurrentGuestResponse:
        return cls(
            name=stay.guest_name,
            reservation_id=stay.reservation_id,
            folio=stay.folio,
            check_in_date=stay.check_in_date,
            check_out_date=stay.check_out_date,
        )


class BoardNextArrivalResponse(BaseModel):
    reservation_id: int
    folio: str
    guest_name: str
    check_in_date: date
    check_out_date: date

    @classmethod
    def from_stay(cls, stay: BoardStay) -> BoardNextArrivalResponse:
        return cls(
            reservation_id=stay.reservation_id,
            folio=stay.folio,
            guest_name=stay.guest_name,
            check_in_date=stay.check_in_date,
            check_out_date=stay.check_out_date,
        )


class BoardAssigneeResponse(BaseModel):
    id: int
    full_name: str

    @classmethod
    def from_assignee(cls, assignee: BoardAssignee) -> BoardAssigneeResponse:
        return cls(id=assignee.id, full_name=assignee.full_name)


class BoardCleaningTaskResponse(BaseModel):
    id: int
    status: CleaningTaskStatus
    assignee: BoardAssigneeResponse | None

    @classmethod
    def from_task(cls, task: BoardCleaningTask) -> BoardCleaningTaskResponse:
        return cls(
            id=task.id,
            status=task.status,
            assignee=(
                BoardAssigneeResponse.from_assignee(task.assignee)
                if task.assignee is not None
                else None
            ),
        )


class BoardMaintenanceReportResponse(BaseModel):
    id: int
    description: str
    status: MaintenanceStatus
    blocks_room: bool
    created_at: datetime

    @classmethod
    def from_report(cls, report: BoardMaintenanceReport) -> BoardMaintenanceReportResponse:
        return cls(
            id=report.id,
            description=report.description,
            status=report.status,
            blocks_room=report.blocks_room,
            created_at=report.created_at,
        )


class BoardMaintenanceResponse(BaseModel):
    """`count` is every open report; `items` only the latest few."""

    count: int
    items: list[BoardMaintenanceReportResponse]

    @classmethod
    def from_maintenance(cls, maintenance: BoardMaintenance) -> BoardMaintenanceResponse:
        return cls(
            count=maintenance.count,
            items=[BoardMaintenanceReportResponse.from_report(r) for r in maintenance.reports],
        )


class RoomBoardEntryResponse(BaseModel):
    id: int
    code: str
    room_type: BoardRoomTypeResponse
    location: BoardLocationResponse
    status: RoomStatus
    current_guest: BoardCurrentGuestResponse | None
    next_arrival: BoardNextArrivalResponse | None
    cleaning_task: BoardCleaningTaskResponse | None
    open_maintenance_reports: BoardMaintenanceResponse

    @classmethod
    def from_room(cls, room: BoardRoom) -> RoomBoardEntryResponse:
        return cls(
            id=room.id,
            code=room.code,
            room_type=BoardRoomTypeResponse(id=room.room_type.id, name=room.room_type.name),
            location=BoardLocationResponse(id=room.location.id, name=room.location.name),
            status=room.status,
            current_guest=(
                BoardCurrentGuestResponse.from_stay(room.current_stay)
                if room.current_stay is not None
                else None
            ),
            next_arrival=(
                BoardNextArrivalResponse.from_stay(room.next_arrival)
                if room.next_arrival is not None
                else None
            ),
            cleaning_task=(
                BoardCleaningTaskResponse.from_task(room.cleaning_task)
                if room.cleaning_task is not None
                else None
            ),
            open_maintenance_reports=BoardMaintenanceResponse.from_maintenance(room.maintenance),
        )
