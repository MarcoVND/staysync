from backend.domain.ports import RoomRepository
from backend.domain.rooms import Room, RoomFilters


class ListRooms:
    """The rooms of the hotel, by location and code, narrowed by the filters of the screen.

    By default only the active ones; the manager's screen asks for the inactive ones too.
    """

    def __init__(self, rooms: RoomRepository) -> None:
        self._rooms = rooms

    async def execute(self, filters: RoomFilters) -> list[Room]:
        return await self._rooms.list_all(filters)
