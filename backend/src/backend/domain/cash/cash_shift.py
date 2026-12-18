from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from backend.domain.errors import ConflictError, DomainError, ModuleAccessDeniedError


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
    counted_cash: Decimal | None = None
    notes: str | None = None
    user_name: str = ""

    @property
    def is_open(self) -> bool:
        return self.closed_at is None

    def ensure_can_be_closed_by(self, user_id: int) -> None:
        """Only the owner closes the shift (even a manager cannot close another user's), and only once."""
        self.ensure_visible_to(user_id)
        if not self.is_open:
            raise CashShiftAlreadyClosedError(self)

    def ensure_visible_to(self, user_id: int) -> None:
        if self.user_id != user_id:
            raise CashShiftNotOwnedError


class OpenShiftAlreadyExistsError(DomainError):
    """The repository found that the user already has an open shift (the partial unique index)."""


class CashShiftAlreadyOpenError(ConflictError):
    """The user already has an open shift: the API answers 409 carrying that shift."""

    CODE = "cash_shift_already_open"
    MESSAGE = "Ya tienes un turno de caja abierto"

    def __init__(self, shift: CashShift) -> None:
        super().__init__(self.CODE, self.MESSAGE)
        self.shift = shift


class CashShiftNotOwnedError(ModuleAccessDeniedError):
    """The shift belongs to another user: the API answers 403 (the shift is of this hotel, so it is no 404)."""


class CashShiftAlreadyClosedError(ConflictError):
    """The shift was already closed (the cut cannot be made twice): the API answers 409."""

    CODE = "cash_shift_already_closed"
    MESSAGE = "El turno de caja ya está cerrado"

    def __init__(self, shift: CashShift) -> None:
        super().__init__(self.CODE, self.MESSAGE)
        self.shift = shift
