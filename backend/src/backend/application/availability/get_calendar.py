from dataclasses import dataclass

from backend.application.availability.hotel_inventory import HotelInventoryLoader
from backend.domain.availability import RoomBooking, StayRange
from backend.domain.rooms import Room


@dataclass(frozen=True, slots=True)
class CalendarRoom:
    room: Room
    bookings: list[RoomBooking]


@dataclass(frozen=True, slots=True)
class CalendarLocation:
    id: int
    name: str
    rooms: list[CalendarRoom]


@dataclass(frozen=True, slots=True)
class AvailabilityCalendar:
    stay: StayRange
    locations: list[CalendarLocation]


class GetAvailabilityCalendar:
    """Every active room of the hotel, grouped by location, with the reservations that hold it (HU-12).

    Out-of-service rooms are included (the screen shades them); released reservations are not.
    """

    def __init__(self, inventory: HotelInventoryLoader) -> None:
        self._inventory = inventory

    async def execute(
        self, stay: StayRange, *, location_id: int | None = None, room_type_id: int | None = None
    ) -> AvailabilityCalendar:
        inventory = await self._inventory.load(
            stay, location_id=location_id, room_type_id=room_type_id
        )
        locations: dict[int, CalendarLocation] = {}
        for room in inventory.rooms:  # already ordered by location, then by room code
            location = locations.setdefault(
                room.location.id, CalendarLocation(room.location.id, room.location.name, [])
            )
            location.rooms.append(CalendarRoom(room, inventory.bookings_by_room.get(room.id, [])))
        return AvailabilityCalendar(stay, list(locations.values()))
