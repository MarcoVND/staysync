from typing import Annotated

from fastapi import APIRouter, Depends, Response

from backend.api.access_control import require_module
from backend.api.dependencies import get_current_user, get_maintenance_photo
from backend.application.maintenance import GetMaintenancePhoto
from backend.domain.access import Module
from backend.domain.maintenance import MAINTENANCE_PHOTO_CONTENT_TYPE
from backend.domain.users import User

# The three roles of the hotel may see the photos: the cleaning staff reports the failures and the
# manager and the receptionist follow them up. They all have the `housekeeping` module, so no new
# module is needed; it is the closest one to the maintenance flow (HU-28 will use it too).
router = APIRouter(
    prefix="/mantenimiento",
    tags=["maintenance"],
    dependencies=[Depends(require_module(Module.HOUSEKEEPING))],
)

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
