from collections.abc import Sequence

from backend.application.cleaning.list_cleaning_tasks import ListCleaningTasks
from backend.domain.cleaning import CleaningTaskCard, CleaningTaskFilters
from backend.domain.enums import CleaningTaskStatus


class ListPendingCleaningTasks:
    """The `pending` tasks of the employee's own location, the oldest first (HU-26).

    An employee without location sees none: the list is empty, not an error.
    """

    def __init__(self, list_tasks: ListCleaningTasks) -> None:
        self._list_tasks = list_tasks

    async def execute(self, location_id: int | None) -> Sequence[CleaningTaskCard]:
        if location_id is None:
            return []
        return await self._list_tasks.execute(
            CleaningTaskFilters(location_id=location_id, status=CleaningTaskStatus.PENDING)
        )


class ListMyCleaningTasks:
    """What the employee has to do: their `assigned` and `in_progress` tasks and the ones they finished today."""

    def __init__(self, list_tasks: ListCleaningTasks) -> None:
        self._list_tasks = list_tasks

    async def execute(self, user_id: int) -> Sequence[CleaningTaskCard]:
        return await self._list_tasks.execute(CleaningTaskFilters(assignee_id=user_id))
