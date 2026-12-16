from backend.domain.ports import RoomTypeRepository
from backend.domain.room_types import RoomType


class ListRoomTypes:
    """The room types of the hotel with their room counts, by name.

    By default only the active ones (what availability and the room form choose from); the manager's
    screen asks for the inactive ones too so they can be reactivated.
    """

    def __init__(self, room_types: RoomTypeRepository) -> None:
        self._room_types = room_types

    async def execute(self, *, include_inactive: bool = False) -> list[RoomType]:
        return await self._room_types.list_all(include_inactive=include_inactive)
