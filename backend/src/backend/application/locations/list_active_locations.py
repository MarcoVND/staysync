from backend.domain.locations import Location
from backend.domain.ports import LocationRepository


class ListActiveLocations:
    def __init__(self, locations: LocationRepository) -> None:
        self._locations = locations

    async def execute(self) -> list[Location]:
        return await self._locations.list_active()
