from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from backend.domain.errors import FieldValidationError

# A calendar of about three months: wide enough to plan a season, small enough to answer fast.
MAX_AVAILABILITY_NIGHTS = 92
CHECK_OUT_AFTER_CHECK_IN_MESSAGE = "La salida debe ser posterior a la llegada"
RANGE_TOO_LONG_MESSAGE = f"El rango no puede pasar de {MAX_AVAILABILITY_NIGHTS} días"
GUESTS_MIN_MESSAGE = "Debe haber al menos una persona"


@dataclass(frozen=True, slots=True)
class StayRange:
    """The nights `[check_in, check_out)`: the night of the check-out day is not part of the stay."""

    check_in: date
    check_out: date

    @classmethod
    def validated(cls, check_in: date, check_out: date) -> StayRange:
        if check_out <= check_in:
            raise FieldValidationError("check_out", CHECK_OUT_AFTER_CHECK_IN_MESSAGE)
        if (check_out - check_in).days > MAX_AVAILABILITY_NIGHTS:
            raise FieldValidationError("check_out", RANGE_TOO_LONG_MESSAGE)
        return cls(check_in, check_out)

    @property
    def nights(self) -> int:
        return (self.check_out - self.check_in).days

    def overlaps(self, check_in: date, check_out: date) -> bool:
        """Whether another `[check_in, check_out)` shares at least one night with this range."""
        return check_in < self.check_out and check_out > self.check_in

    @property
    def last_night(self) -> date:
        return self.check_out - timedelta(days=1)

    def days(self) -> Iterator[date]:
        for offset in range(self.nights):
            yield self.check_in + timedelta(days=offset)


def validated_guests(guests: int) -> int:
    if guests < 1:
        raise FieldValidationError("guests", GUESTS_MIN_MESSAGE)
    return guests
