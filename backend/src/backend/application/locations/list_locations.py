from backend.domain.locations import Location
from backend.domain.ports import LocationRepository


class ListLocations:
    """The locations of the hotel with their active rooms count, by name.

    By default only the active ones (what a form needs to choose from); the manager's screen asks
    for the inactive ones too so they can be reactivated.
    """

    def __init__(self, locations: LocationRepository) -> None:
        self._locations = locations

    async def execute(self, *, include_inactive: bool = False) -> list[Location]:
        return await self._locations.list_all(include_inactive=include_inactive)
