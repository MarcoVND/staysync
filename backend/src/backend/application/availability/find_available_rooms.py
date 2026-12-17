from dataclasses import dataclass
from decimal import Decimal

from backend.application.availability.hotel_inventory import HotelInventoryLoader
from backend.application.rates import StayQuote, build_stay_quote
from backend.domain.availability import StayRange, is_room_available, validated_guests
from backend.domain.ports import SeasonRepository
from backend.domain.room_types import RoomType
from backend.domain.rooms import Room


@dataclass(frozen=True, slots=True)
class AvailableRoom:
    """A free room with what the stay would cost in it (people above the included ones paid in)."""

    room: Room
    room_type: RoomType
    nightly_rate: Decimal
    estimated_total: Decimal


@dataclass(frozen=True, slots=True)
class AvailabilityResult:
    stay: StayRange
    guests: int
    rooms: list[AvailableRoom]


class FindAvailableRooms:
    """The rooms that are free for a stay and a number of people, with their rate (HU-12).

    Everything is read with a fixed number of queries: the rooms, the types, the seasons and the
    bookings are loaded once; each room type is priced once with the shared rate service.
    """

    def __init__(self, inventory: HotelInventoryLoader, seasons: SeasonRepository) -> None:
        self._inventory = inventory
        self._seasons = seasons

    async def execute(
        self,
        stay: StayRange,
        *,
        guests: int,
        location_id: int | None = None,
        room_type_id: int | None = None,
        ignoring_reservation_id: int | None = None,
    ) -> AvailabilityResult:
        """`ignoring_reservation_id` is the reservation being changed (HU-15): its own rooms count as free."""
        validated_guests(guests)
        inventory = await self._inventory.load(
            stay, location_id=location_id, room_type_id=room_type_id
        )
        free: list[tuple[Room, RoomType]] = []
        for room in inventory.rooms:
            room_type = inventory.room_types[room.room_type.id]
            bookings = [
                booking
                for booking in inventory.bookings_by_room.get(room.id, ())
                if booking.reservation_id != ignoring_reservation_id
            ]
            if is_room_available(room, room_type, bookings, stay, guests):
                free.append((room, room_type))
        if not free:
            return AvailabilityResult(stay, guests, [])

        seasons = await self._seasons.list_active_covering(stay.check_in, stay.last_night)
        quotes: dict[int, StayQuote] = {}
        for _, room_type in free:
            if room_type.id not in quotes:
                quotes[room_type.id] = build_stay_quote(
                    room_type, seasons, stay.check_in, stay.check_out, guests
                )
        return AvailabilityResult(
            stay,
            guests,
            [
                AvailableRoom(
                    room,
                    room_type,
                    nightly_rate=quotes[room_type.id].average_night_total,
                    estimated_total=quotes[room_type.id].total,
                )
                for room, room_type in free
            ],
        )
