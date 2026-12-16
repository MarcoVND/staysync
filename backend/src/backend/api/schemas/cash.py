from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from backend.domain.cash import CashShift


class CashShiftResponse(BaseModel):
    id: int
    user_id: int
    location_id: int
    location_name: str
    opening_float: Decimal
    opened_at: datetime
    closed_at: datetime | None

    @classmethod
    def from_shift(cls, shift: CashShift) -> CashShiftResponse:
        return cls(
            id=shift.id,
            user_id=shift.user_id,
            location_id=shift.location_id,
            location_name=shift.location_name,
            opening_float=shift.opening_float,
            opened_at=shift.opened_at,
            closed_at=shift.closed_at,
        )


class OpenCashShiftRequest(BaseModel):
    """Shape only; the business rules (sign, decimals, active location) live in `OpenCashShift`."""

    location_id: int
    opening_float: Decimal = Field(allow_inf_nan=False)
