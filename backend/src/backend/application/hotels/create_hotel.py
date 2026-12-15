from backend.domain.hotels import validate_hotel_slug
from backend.domain.ports import HotelRepository


class CreateHotel:
    def __init__(self, hotels: HotelRepository) -> None:
        self._hotels = hotels

    async def execute(self, name: str, slug: str, timezone: str) -> int:
        return await self._hotels.provision(name.strip(), validate_hotel_slug(slug), timezone)
