from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from backend.domain.enums import MaintenanceStatus, RoomStatus
from backend.domain.maintenance import MaintenancePerson, MaintenanceReport
from backend.domain.pagination import Page


class MaintenancePersonResponse(BaseModel):
    id: int
    full_name: str

    @classmethod
    def from_person(cls, person: MaintenancePerson) -> MaintenancePersonResponse:
        return cls(id=person.id, full_name=person.full_name)


class MaintenanceRoomResponse(BaseModel):
    """`status` is the one the room has now: after closing a report it tells how the room was left."""

    id: int
    code: str
    location_id: int
    location_name: str
    status: RoomStatus


class MaintenanceReportResponse(BaseModel):
    """`has_photo`: it is downloaded apart, with `GET /api/mantenimiento/reportes/{id}/foto`."""

    id: int
    room: MaintenanceRoomResponse
    description: str
    status: MaintenanceStatus
    blocks_room: bool
    has_photo: bool
    reported_by: MaintenancePersonResponse
    created_at: datetime
    resolution_notes: str | None
    closed_by: MaintenancePersonResponse | None
    closed_at: datetime | None

    @classmethod
    def from_report(cls, report: MaintenanceReport) -> MaintenanceReportResponse:
        return cls(
            id=report.id,
            room=MaintenanceRoomResponse(
                id=report.room.id,
                code=report.room.code,
                location_id=report.room.location_id,
                location_name=report.room.location_name,
                status=report.room.status,
            ),
            description=report.description,
            status=report.status,
            blocks_room=report.blocks_room,
            has_photo=report.has_photo,
            reported_by=MaintenancePersonResponse.from_person(report.reported_by),
            created_at=report.created_at,
            resolution_notes=report.resolution_notes,
            closed_by=(
                MaintenancePersonResponse.from_person(report.closed_by)
                if report.closed_by
                else None
            ),
            closed_at=report.closed_at,
        )


class MaintenanceReportPageResponse(BaseModel):
    items: list[MaintenanceReportResponse]
    total: int
    page: int
    page_size: int

    @classmethod
    def from_page(cls, page: Page[MaintenanceReport]) -> MaintenanceReportPageResponse:
        return cls(
            items=[MaintenanceReportResponse.from_report(item) for item in page.items],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
        )


class UpdateMaintenanceReportRequest(BaseModel):
    """The only change besides closing (which needs its notes): the repair starts."""

    status: Literal["in_progress"]


class CloseMaintenanceReportRequest(BaseModel):
    resolution_notes: str
