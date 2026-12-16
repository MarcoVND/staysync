from dataclasses import dataclass

from backend.domain.availability import RoomBooking, StayRange, group_by_room
from backend.domain.ports import RoomBookingRepository, RoomRepository, RoomTypeRepository
from backend.domain.room_types import RoomType
from backend.domain.rooms import Room, RoomFilters


@dataclass(frozen=True, slots=True)
class HotelInventory:
    """The active rooms of the hotel with their types and the reservations that hold them in a range."""

    rooms: list[Room]
    room_types: dict[int, RoomType]
    bookings_by_room: dict[int, list[RoomBooking]]


class HotelInventoryLoader:
    """Loads the inventory with a fixed number of queries, however many rooms there are (no N+1)."""

    def __init__(
        self,
        rooms: RoomRepository,
        room_types: RoomTypeRepository,
        bookings: RoomBookingRepository,
    ) -> None:
        self._rooms = rooms
        self._room_types = room_types
        self._bookings = bookings

    async def load(
        self, stay: StayRange, *, location_id: int | None, room_type_id: int | None
    ) -> HotelInventory:
        rooms = await self._rooms.list_all(
            RoomFilters(location_id=location_id, room_type_id=room_type_id)
        )
        room_types = {
            room_type.id: room_type
            for room_type in await self._room_types.list_all(include_inactive=True)
        }
        bookings = await self._bookings.list_holding(stay.check_in, stay.check_out)
        return HotelInventory(rooms, room_types, group_by_room(bookings))
