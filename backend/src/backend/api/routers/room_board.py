from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.api.access_control import require_module
from backend.api.dependencies import get_current_user, get_get_room_board
from backend.api.schemas.room_board import RoomBoardEntryResponse
from backend.application.room_board import GetRoomBoard
from backend.domain.access import Module
from backend.domain.enums import RoomStatus
from backend.domain.room_board import RoomBoardFilters
from backend.domain.users import User

# Like the room catalog, the board is read by every role with the `rooms` module; the cleaning staff
# only sees their own location.
router = APIRouter(
    prefix="/habitaciones",
    tags=["room-board"],
    dependencies=[Depends(require_module(Module.ROOMS))],
)


@router.get("/estado", response_model=list[RoomBoardEntryResponse])
async def get_room_board(
    get_room_board_use_case: Annotated[GetRoomBoard, Depends(get_get_room_board)],
    user: Annotated[User, Depends(get_current_user)],
    location_id: int | None = None,
    room_status: Annotated[RoomStatus | None, Query(alias="status")] = None,
) -> list[RoomBoardEntryResponse]:
    """The active rooms with their status, the guest in them or the next arrival, the open cleaning task and the open maintenance reports.

    Sorted by location and code; `location_id` and `status` narrow it. The cleaning staff only gets the rooms of their location.
    """
    rooms = await get_room_board_use_case.execute(
        user, RoomBoardFilters(location_id=location_id, status=room_status)
    )
    return [RoomBoardEntryResponse.from_room(room) for room in rooms]
