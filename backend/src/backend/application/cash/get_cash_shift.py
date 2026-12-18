from backend.application.cash.cash_shift_detail_loader import CashShiftDetailLoader
from backend.application.shared.require_found import require_found
from backend.domain.cash import CashShiftDetail
from backend.domain.ports import CashShiftRepository
from backend.domain.users import User, UserRole


class GetCashShift:
    """The summary and the payments of a shift (open: «Mi turno»; closed: the cut). HU-23.

    The manager reads any shift of the hotel; the receptionist only their own (403 otherwise).
    A shift of another hotel does not exist for the request (404).
    """

    def __init__(self, shifts: CashShiftRepository, loader: CashShiftDetailLoader) -> None:
        self._shifts = shifts
        self._loader = loader

    async def execute(self, shift_id: int, viewer: User) -> CashShiftDetail:
        shift = require_found("cash_shift", await self._shifts.get_by_id(shift_id))
        if viewer.role is not UserRole.MANAGER:
            shift.ensure_visible_to(viewer.id)
        return await self._loader.load(shift)
