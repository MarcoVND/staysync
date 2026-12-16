from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_room_type,
    get_current_user,
    get_list_room_types,
    get_request_context,
    get_update_room_type,
)
from backend.api.schemas import CreateRoomTypeRequest, RoomTypeResponse, UpdateRoomTypeRequest
from backend.application.room_types import (
    CreateRoomType,
    CreateRoomTypeCommand,
    ListRoomTypes,
    UpdateRoomType,
    UpdateRoomTypeCommand,
)
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.users import User

# Reading is open to the roles that need the catalog (`room_types`: the manager and the
# receptionist, for availability); writing is the manager's (`configuration`).
router = APIRouter(prefix="/tipos-habitacion", tags=["room-types"])


@router.get(
    "",
    response_model=list[RoomTypeResponse],
    dependencies=[Depends(require_module(Module.ROOM_TYPES))],
)
async def list_room_types(
    list_room_types_use_case: Annotated[ListRoomTypes, Depends(get_list_room_types)],
    user: Annotated[User, Depends(get_current_user)],
    include_inactive: bool = False,
) -> list[RoomTypeResponse]:
    """Active room types; `include_inactive` (manager only) adds the closed ones for the config screen."""
    if include_inactive and not ROLE_ACCESS[user.role].allows(Module.CONFIGURATION):
        raise ModuleAccessDeniedError
    room_types = await list_room_types_use_case.execute(include_inactive=include_inactive)
    return [RoomTypeResponse.from_room_type(room_type) for room_type in room_types]


@router.post(
    "",
    response_model=RoomTypeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def create_room_type(
    body: CreateRoomTypeRequest,
    create_room_type_use_case: Annotated[CreateRoomType, Depends(get_create_room_type)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> RoomTypeResponse:
    room_type = await create_room_type_use_case.execute(
        CreateRoomTypeCommand(
            name=body.name,
            category=body.category,
            description=body.description,
            included_capacity=body.included_capacity,
            max_capacity=body.max_capacity,
            base_price=body.base_price,
            extra_person_price=body.extra_person_price,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return RoomTypeResponse.from_room_type(room_type)


@router.patch(
    "/{room_type_id}",
    response_model=RoomTypeResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_room_type(
    room_type_id: int,
    body: UpdateRoomTypeRequest,
    update_room_type_use_case: Annotated[UpdateRoomType, Depends(get_update_room_type)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> RoomTypeResponse:
    command = UpdateRoomTypeCommand(
        room_type_id=room_type_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **body.sent_changes(),  # type: ignore[arg-type]
    )
    return RoomTypeResponse.from_room_type(await update_room_type_use_case.execute(command))
