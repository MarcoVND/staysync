from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from backend.domain.errors import ConflictError, DomainError


@dataclass(frozen=True, slots=True)
class CashShift:
    """The cash shift of a user in a location: from the opening float to the cut (closed_at)."""

    id: int
    user_id: int
    location_id: int
    location_name: str
    opening_float: Decimal
    opened_at: datetime
    closed_at: datetime | None = None

    @property
    def is_open(self) -> bool:
        return self.closed_at is None


class OpenShiftAlreadyExistsError(DomainError):
    """The repository found that the user already has an open shift (the partial unique index)."""


class CashShiftAlreadyOpenError(ConflictError):
    """The user already has an open shift: the API answers 409 carrying that shift."""

    CODE = "cash_shift_already_open"
    MESSAGE = "Ya tienes un turno de caja abierto"

    def __init__(self, shift: CashShift) -> None:
        super().__init__(self.CODE, self.MESSAGE)
        self.shift = shift
