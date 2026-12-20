from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.api.access_control import require_module
from backend.api.dependencies import (
    RequestContext,
    get_create_room,
    get_current_user,
    get_list_rooms,
    get_realtime_event_publisher,
    get_request_context,
    get_update_room,
)
from backend.api.schemas import CreateRoomRequest, RoomResponse, UpdateRoomRequest
from backend.application.rooms import (
    CreateRoom,
    CreateRoomCommand,
    ListRooms,
    UpdateRoom,
    UpdateRoomCommand,
)
from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.enums import RoomStatus
from backend.domain.errors import ModuleAccessDeniedError
from backend.domain.ports import RealtimeEventPublisher
from backend.domain.realtime import RealtimeEvent
from backend.domain.rooms import RoomFilters
from backend.domain.users import User

# Reading is open to every role (`rooms`); writing is the manager's (`configuration`).
router = APIRouter(prefix="/habitaciones", tags=["rooms"])

# The fields of a room that decide whether and where it appears on the room status board.
BOARD_CHANGES = frozenset({"is_active", "location_id"})


@router.get(
    "",
    response_model=list[RoomResponse],
    dependencies=[Depends(require_module(Module.ROOMS))],
)
async def list_rooms(
    list_rooms_use_case: Annotated[ListRooms, Depends(get_list_rooms)],
    user: Annotated[User, Depends(get_current_user)],
    location_id: int | None = None,
    room_type_id: int | None = None,
    room_status: Annotated[RoomStatus | None, Query(alias="status")] = None,
    include_inactive: bool = False,
) -> list[RoomResponse]:
    """Active rooms; `include_inactive` (manager only) adds the closed ones for the config screen."""
    if include_inactive and not ROLE_ACCESS[user.role].allows(Module.CONFIGURATION):
        raise ModuleAccessDeniedError
    rooms = await list_rooms_use_case.execute(
        RoomFilters(
            location_id=location_id,
            room_type_id=room_type_id,
            status=room_status,
            include_inactive=include_inactive,
        )
    )
    return [RoomResponse.from_room(room) for room in rooms]


@router.post(
    "",
    response_model=RoomResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def create_room(
    body: CreateRoomRequest,
    create_room_use_case: Annotated[CreateRoom, Depends(get_create_room)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> RoomResponse:
    room = await create_room_use_case.execute(
        CreateRoomCommand(
            code=body.code,
            location_id=body.location_id,
            room_type_id=body.room_type_id,
            notes=body.notes,
            actor=context.actor,
            ip_address=context.ip_address,
        )
    )
    return RoomResponse.from_room(room)


@router.patch(
    "/{room_id}",
    response_model=RoomResponse,
    dependencies=[Depends(require_module(Module.CONFIGURATION))],
)
async def update_room(
    room_id: int,
    body: UpdateRoomRequest,
    update_room_use_case: Annotated[UpdateRoom, Depends(get_update_room)],
    publisher: Annotated[RealtimeEventPublisher, Depends(get_realtime_event_publisher)],
    user: Annotated[User, Depends(get_current_user)],
    context: Annotated[RequestContext, Depends(get_request_context)],
) -> RoomResponse:
    changes = body.sent_changes()
    command = UpdateRoomCommand(
        room_id=room_id,
        actor=context.actor,
        ip_address=context.ip_address,
        **changes,  # type: ignore[arg-type]
    )
    room = await update_room_use_case.execute(command)
    if BOARD_CHANGES & changes.keys():
        # Closing, reopening or moving a room adds it to or takes it out of the boards of the rooms
        # (the room board only lists active rooms, by location): they refetch.
        await publisher.publish(
            [RealtimeEvent.room_status_changed(user.hotel_id, room.id, room.status)]
        )
    return RoomResponse.from_room(room)
