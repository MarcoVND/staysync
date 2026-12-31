from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from backend.api.access_control import require_authenticated_role
from backend.api.dependencies import (
    get_current_user,
    get_list_my_notifications,
    get_mark_all_notifications_read,
    get_mark_notification_read,
)
from backend.api.schemas.notifications import NotificationPageResponse
from backend.application.notifications import (
    ListMyNotifications,
    MarkAllNotificationsRead,
    MarkNotificationRead,
)
from backend.domain.pagination import DEFAULT_PAGE_SIZE, MAX_PAGE_SIZE, PageRequest
from backend.domain.users import User

# Each user reads their own notices, whatever their role: it needs no module.
router = APIRouter(
    prefix="/notificaciones",
    tags=["notifications"],
    dependencies=[Depends(require_authenticated_role())],
)


@router.get("", response_model=NotificationPageResponse)
async def list_notifications(
    user: Annotated[User, Depends(get_current_user)],
    use_case: Annotated[ListMyNotifications, Depends(get_list_my_notifications)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> NotificationPageResponse:
    """The notices of the user, the latest first; `unread_count` is the number of the bell."""
    return NotificationPageResponse.from_inbox(
        await use_case.execute(user.id, PageRequest(page, page_size))
    )


@router.post("/leidas", status_code=status.HTTP_204_NO_CONTENT)
async def mark_all_read(
    user: Annotated[User, Depends(get_current_user)],
    use_case: Annotated[MarkAllNotificationsRead, Depends(get_mark_all_notifications_read)],
) -> Response:
    await use_case.execute(user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{notification_id}/leida", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(
    notification_id: int,
    user: Annotated[User, Depends(get_current_user)],
    use_case: Annotated[MarkNotificationRead, Depends(get_mark_notification_read)],
) -> Response:
    """Repeating it is not an error. 404 if the notice does not exist or is of somebody else."""
    await use_case.execute(user.id, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
