from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_housekeeping_staff, require_module
from backend.api.dependencies import (
    RequestContext,
    get_current_user,
    get_list_my_cleaning_tasks,
    get_list_pending_cleaning_tasks,
    get_realtime_event_publisher,
    get_request_context,
    get_take_cleaning_task,
)
from backend.api.schemas.cleaning import CleaningTaskResponse
from backend.application.cleaning import (
    ListMyCleaningTasks,
    ListPendingCleaningTasks,
    TakeCleaningTask,
    TakeCleaningTaskCommand,
)
from backend.domain.access import Module
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.users import User

# The cleaning staff's own screens (HU-26). The front desk has `/limpieza` and gets 403 here.
router = APIRouter(
    prefix="/limpieza",
    tags=["cleaning"],
    dependencies=[
        Depends(require_module(Module.HOUSEKEEPING)),
        Depends(require_housekeeping_staff),
    ],
)


@router.get("/pendientes", response_model=list[CleaningTaskResponse])
async def list_pending_tasks(
    use_case: Annotated[ListPendingCleaningTasks, Depends(get_list_pending_cleaning_tasks)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[CleaningTaskResponse]:
    """The `pending` tasks of the employee's own location, the oldest first. Empty without a location."""
    tasks = await use_case.execute(user.location_id)
    return [CleaningTaskResponse.from_card(task) for task in tasks]


@router.get("/mis-tareas", response_model=list[CleaningTaskResponse])
async def list_my_tasks(
    use_case: Annotated[ListMyCleaningTasks, Depends(get_list_my_cleaning_tasks)],
    user: Annotated[User, Depends(get_current_user)],
) -> list[CleaningTaskResponse]:
    """The employee's `assigned` and `in_progress` tasks and the ones they finished today, the oldest first."""
    tasks = await use_case.execute(user.id)
    return [CleaningTaskResponse.from_card(task) for task in tasks]


@router.post("/tareas/{task_id}/tomar", response_model=CleaningTaskResponse)
async def take_task(
    task_id: int,
    use_case: Annotated[TakeCleaningTask, Depends(get_take_cleaning_task)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CleaningTaskResponse:
    """The employee takes a `pending` task of their location, so nobody else can.

    404 if the task does not exist or is of another location; 409 `task_taken` if somebody took it or was
    given it first. The real-time event is queued in the transaction and goes out when it commits.
    """
    taken = await use_case.execute(
        TakeCleaningTaskCommand(
            hotel_id=user.hotel_id,
            task_id=task_id,
            user_id=user.id,
            user_location_id=user.location_id,
            ip_address=context.ip_address,
        )
    )
    await publisher.publish(taken.events)
    return CleaningTaskResponse.from_card(taken.task)
