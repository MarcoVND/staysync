from backend.application.shared.require_found import require_found
from backend.domain.cash import CashShift, CashShiftDetail
from backend.domain.ports import CashShiftReader


class CashShiftDetailLoader:
    """Adds the cut summary and the payments to a shift: what every single-shift endpoint answers."""

    def __init__(self, reader: CashShiftReader) -> None:
        self._reader = reader

    async def load(self, shift: CashShift) -> CashShiftDetail:
        return CashShiftDetail(
            shift=shift,
            summary=require_found("cash_shift", await self._reader.get_summary(shift.id)),
            payments=await self._reader.list_payments(shift.id),
        )
