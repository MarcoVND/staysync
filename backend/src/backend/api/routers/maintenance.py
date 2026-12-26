from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_close_report,
    get_current_user,
    get_get_maintenance_report,
    get_list_maintenance_reports,
    get_maintenance_photo,
    get_realtime_event_publisher,
    get_report_failure,
    get_request_context,
    get_start_repair,
)
from backend.api.schemas.maintenance import (
    CloseMaintenanceReportRequest,
    MaintenanceReportPageResponse,
    MaintenanceReportResponse,
    UpdateMaintenanceReportRequest,
)
from backend.application.maintenance import (
    CloseReport,
    CloseReportCommand,
    GetMaintenancePhoto,
    GetMaintenanceReport,
    ListMaintenanceReports,
    ReportFailure,
    ReportFailureCommand,
    StartRepair,
    StartRepairCommand,
)
from backend.domain.access import Module
from backend.domain.enums import MaintenanceStatus
from backend.domain.maintenance import (
    MAINTENANCE_PHOTO_CONTENT_TYPE,
    MAX_MAINTENANCE_PHOTO_BYTES,
    MaintenanceReportFilters,
)
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.users import User

# The three roles of the hotel may report a failure and see the photos: they all have the `housekeeping`
# module, so no new module is needed.
router = APIRouter(
    prefix="/mantenimiento",
    tags=["maintenance"],
    dependencies=[Depends(require_module(Module.HOUSEKEEPING))],
)

# The follow-up belongs to the front desk: the receptionist only consults it, and the changes are the
# manager's (`configuration`, like the rest of what only they may write).
follow_up_router = APIRouter(
    prefix="/mantenimiento",
    tags=["maintenance"],
    dependencies=[Depends(require_module(Module.FRONT_DESK))],
)
MANAGER_ONLY = [Depends(require_module(Module.CONFIGURATION))]

# `no-store`: the photo is fetched with the session's token (an `<img>` cannot send it), so it must not
# stay in the browser cache, where the next person of a shared phone could see it without logging in.
PHOTO_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
}


@router.get(
    "/reportes/{report_id}/foto",
    response_class=Response,
    responses={200: {"content": {MAINTENANCE_PHOTO_CONTENT_TYPE: {}}}},
)
async def download_report_photo(
    report_id: int,
    get_photo_use_case: Annotated[GetMaintenancePhoto, Depends(get_maintenance_photo)],
    user: Annotated[User, Depends(get_current_user)],
) -> Response:
    """The JPEG of the report's photo. 404 if the report is not of the hotel of the session or has no photo."""
    content = await get_photo_use_case.execute(report_id, user.hotel_id)
    return Response(
        content=content, media_type=MAINTENANCE_PHOTO_CONTENT_TYPE, headers=PHOTO_HEADERS
    )


@router.post("", response_model=MaintenanceReportResponse, status_code=status.HTTP_201_CREATED)
async def report_failure(
    use_case: Annotated[ReportFailure, Depends(get_report_failure)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
    room_id: Annotated[int, Form()],
    description: Annotated[str, Form()] = "",
    blocks_room: Annotated[bool, Form()] = False,
    photo: Annotated[UploadFile | None, File()] = None,
) -> MaintenanceReportResponse:
    """Report a failure (`multipart/form-data`); with `blocks_room` the room becomes «Fuera de servicio».

    404 if the room does not exist or, for the cleaning staff, is of another location; 422 on `description`,
    `room_id` (closed room) or `photo`. The managers are notified.
    """
    reported = await use_case.execute(
        ReportFailureCommand(
            hotel_id=user.hotel_id,
            room_id=room_id,
            description=description,
            blocks_room=blocks_room,
            # One byte over the limit is enough to know it is too heavy: the rest never gets to memory.
            photo=await photo.read(MAX_MAINTENANCE_PHOTO_BYTES + 1) if photo is not None else None,
            reported_by=user.id,
            reporter_role=user.role,
            reporter_location_id=user.location_id,
            ip_address=context.ip_address,
        )
    )
    await publisher.publish(reported.events)
    return MaintenanceReportResponse.from_report(reported.report)


@follow_up_router.get("", response_model=MaintenanceReportPageResponse)
async def list_reports(
    use_case: Annotated[ListMaintenanceReports, Depends(get_list_maintenance_reports)],
    status_filter: Annotated[list[MaintenanceStatus] | None, Query(alias="status")] = None,
    location_id: int | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> MaintenanceReportPageResponse:
    """The reports, the latest first; `status` (repeatable) and `location_id` narrow them."""
    result = await use_case.execute(
        MaintenanceReportFilters(frozenset(status_filter or ()), location_id),
        PageRequest(page, page_size),
    )
    return MaintenanceReportPageResponse.from_page(result)


@follow_up_router.get("/{report_id}", response_model=MaintenanceReportResponse)
async def get_report(
    report_id: int,
    use_case: Annotated[GetMaintenanceReport, Depends(get_get_maintenance_report)],
) -> MaintenanceReportResponse:
    return MaintenanceReportResponse.from_report(await use_case.execute(report_id))


@follow_up_router.patch(
    "/{report_id}", response_model=MaintenanceReportResponse, dependencies=MANAGER_ONLY
)
async def update_report(
    report_id: int,
    _body: UpdateMaintenanceReportRequest,
    use_case: Annotated[StartRepair, Depends(get_start_repair)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> MaintenanceReportResponse:
    """The manager takes the report «En proceso». 409 `maintenance_report_invalid_transition` unless it is `open`."""
    started = await use_case.execute(
        StartRepairCommand(user.hotel_id, report_id, user.id, context.ip_address)
    )
    await publisher.publish(started.events)
    return MaintenanceReportResponse.from_report(started.report)


@follow_up_router.post(
    "/{report_id}/cerrar", response_model=MaintenanceReportResponse, dependencies=MANAGER_ONLY
)
async def close_report(
    report_id: int,
    body: CloseMaintenanceReportRequest,
    use_case: Annotated[CloseReport, Depends(get_close_report)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> MaintenanceReportResponse:
    """The manager closes the report with its notes; `room.status` says how the room was left.

    The room goes back to its real status unless another open report blocks it. 409
    `maintenance_report_invalid_transition` if it is already closed; 422 without `resolution_notes`.
    """
    closed = await use_case.execute(
        CloseReportCommand(
            user.hotel_id, report_id, user.id, body.resolution_notes, context.ip_address
        )
    )
    await publisher.publish(closed.events)
    return MaintenanceReportResponse.from_report(closed.report)
