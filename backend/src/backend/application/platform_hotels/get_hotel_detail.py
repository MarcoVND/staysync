from backend.application.shared.require_found import require_found
from backend.domain.hotels import HOTEL_HISTORY_LIMIT, HotelDetail, HotelRecord
from backend.domain.ports import (
    HotelManagerDirectory,
    PlatformAuditHistory,
    PlatformHotelRepository,
)


class HotelDetailLoader:
    """The hotel with its managers and its latest platform log entries (HU-39)."""

    def __init__(
        self,
        managers: HotelManagerDirectory,
        history: PlatformAuditHistory,
    ) -> None:
        self._managers = managers
        self._history = history

    async def load(self, hotel: HotelRecord) -> HotelDetail:
        return HotelDetail(
            hotel=hotel,
            managers=await self._managers.managers_of(hotel.id),
            history=await self._history.recent_for_hotel(hotel.id, HOTEL_HISTORY_LIMIT),
        )


class GetHotelDetail:
    def __init__(self, hotels: PlatformHotelRepository, loader: HotelDetailLoader) -> None:
        self._hotels = hotels
        self._loader = loader

    async def execute(self, hotel_id: int) -> HotelDetail:
        hotel = require_found("hotel", await self._hotels.get_by_id(hotel_id))
        return await self._loader.load(hotel)
