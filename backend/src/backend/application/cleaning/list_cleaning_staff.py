from collections.abc import Sequence

from backend.application.shared.require_found import require_found
from backend.domain.cleaning import CleaningStaffMember
from backend.domain.ports import CleaningTaskReader, LocationRepository


class ListCleaningStaff:
    """The housekeeping employees a task of a location can be given to, with the tasks each one has open.

    Only the active employees assigned to that location; 404 if the location does not exist (or is another hotel's).
    """

    def __init__(self, reader: CleaningTaskReader, locations: LocationRepository) -> None:
        self._reader = reader
        self._locations = locations

    async def execute(self, location_id: int) -> Sequence[CleaningStaffMember]:
        require_found("location", await self._locations.get_by_id(location_id))
        return await self._reader.list_staff(location_id)
