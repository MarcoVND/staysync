from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_assign_cleaning_task,
    get_current_user,
    get_list_cleaning_staff,
    get_list_cleaning_tasks,
    get_realtime_event_publisher,
    get_request_context,
)
from backend.api.schemas.cleaning import (
    AssignCleaningTaskRequest,
    CleaningStaffResponse,
    CleaningTaskResponse,
)
from backend.application.cleaning import (
    AssignCleaningTask,
    AssignCleaningTaskCommand,
    ListCleaningStaff,
    ListCleaningTasks,
)
from backend.domain.access import Module
from backend.domain.cleaning import CleaningTaskFilters
from backend.domain.enums import CleaningTaskStatus
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.users import User

# The front desk (manager and receptionist) shares the work out. The cleaning staff has its own screen
# (HU-26) and no `front_desk` module, so it gets 403 here.
router = APIRouter(
    prefix="/limpieza",
    tags=["cleaning"],
    dependencies=[Depends(require_module(Module.FRONT_DESK))],
)


@router.get("/personal", response_model=list[CleaningStaffResponse])
async def list_cleaning_staff(
    list_staff_use_case: Annotated[ListCleaningStaff, Depends(get_list_cleaning_staff)],
    location_id: Annotated[int, Query(alias="locacion")],
) -> list[CleaningStaffResponse]:
    """The active housekeeping employees of the location, by name, with the tasks each one has open.

    Only they can be given a task of a room of that location. 404 if the location does not exist.
    """
    staff = await list_staff_use_case.execute(location_id)
    return [CleaningStaffResponse.from_member(member) for member in staff]


@router.get("/tareas", response_model=list[CleaningTaskResponse])
async def list_cleaning_tasks(
    list_tasks_use_case: Annotated[ListCleaningTasks, Depends(get_list_cleaning_tasks)],
    location_id: int | None = None,
    task_status: Annotated[CleaningTaskStatus | None, Query(alias="status")] = None,
) -> list[CleaningTaskResponse]:
    """The open tasks (pending, assigned, in progress) and the ones finished today in the hotel's time zone.

    Oldest first; `location_id` and `status` narrow it. Cancelled tasks are never listed.
    """
    tasks = await list_tasks_use_case.execute(
        CleaningTaskFilters(location_id=location_id, status=task_status)
    )
    return [CleaningTaskResponse.from_card(task) for task in tasks]


@router.post("/tareas/{task_id}/asignar", response_model=CleaningTaskResponse)
async def assign_cleaning_task(
    task_id: int,
    body: AssignCleaningTaskRequest,
    assign_use_case: Annotated[AssignCleaningTask, Depends(get_assign_cleaning_task)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> CleaningTaskResponse:
    """Gives a `pending` task to an employee, or reassigns an `assigned` one; the employee gets the notice «Tarea asignada».

    422 unless the employee is active housekeeping staff of the room's location; 409
    `cleaning_task_not_assignable` if the task is in progress, done or cancelled (an in-progress task is not
    reassigned on purpose). The real-time event is queued in the transaction and goes out when it commits.
    """
    assigned = await assign_use_case.execute(
        AssignCleaningTaskCommand(
            hotel_id=user.hotel_id,
            task_id=task_id,
            assignee_id=body.user_id,
            assigned_by=user.id,
            ip_address=context.ip_address,
        )
    )
    await publisher.publish(assigned.events)
    return CleaningTaskResponse.from_card(assigned.task)
