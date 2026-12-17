from backend.domain.cash import CashShift
from backend.domain.ports import CashShiftRepository


class GetCurrentShift:
    """The open shift of a user, or None. Payments (HU-21) use it to require an open shift (RF-36)."""

    def __init__(self, shifts: CashShiftRepository) -> None:
        self._shifts = shifts

    async def execute(self, user_id: int) -> CashShift | None:
        return await self._shifts.get_open_by_user(user_id)
