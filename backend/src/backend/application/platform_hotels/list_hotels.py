from backend.domain.hotels import MAX_HOTEL_SEARCH_LENGTH, HotelFilters, HotelRecord
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import PlatformHotelRepository


class ListHotels:
    """The client hotels of StaySync for the panel (HU-39): search by name or identifier, filter by status."""

    def __init__(self, hotels: PlatformHotelRepository) -> None:
        self._hotels = hotels

    async def execute(self, filters: HotelFilters, page_request: PageRequest) -> Page[HotelRecord]:
        search = (filters.search or "").strip()[:MAX_HOTEL_SEARCH_LENGTH] or None
        return await self._hotels.list_page(
            HotelFilters(search=search, status=filters.status), page_request
        )
