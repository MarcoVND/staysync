from backend.application.shared.require_found import require_found
from backend.domain.cleaning import CleaningTaskCard
from backend.domain.errors import ResourceNotFoundError
from backend.domain.ports import CleaningTaskReader


class GetMyCleaningTask:
    """The detail of a task of the employee (HU-27). 404 if it is not theirs: the same answer as for «tomar»."""

    def __init__(self, reader: CleaningTaskReader) -> None:
        self._reader = reader

    async def execute(self, task_id: int, user_id: int) -> CleaningTaskCard:
        card = require_found("cleaning_task", await self._reader.get_task(task_id))
        if card.assignee is None or card.assignee.id != user_id:
            raise ResourceNotFoundError("cleaning_task")
        return card
