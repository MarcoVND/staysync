from dataclasses import dataclass
from datetime import date
from decimal import Decimal

MAX_SEASON_NAME_LENGTH = 80  # column `seasons.name`
MIN_PRIORITY = 0
MAX_PRIORITY = 999  # the column is smallint; no hotel needs more levels than this


@dataclass(frozen=True, slots=True)
class SeasonRate:
    """The price per night of one room type during a season. A type without a rate uses its base price."""

    room_type_id: int
    price_per_night: Decimal


@dataclass(frozen=True, slots=True)
class SeasonValues:
    """The editable fields of a season: what is created, edited and stored in the audit log.

    The range is inclusive: both `start_date` and `end_date` are nights of the season. `rates` are
    ordered by room type, so two equal seasons compare equal.
    """

    name: str
    start_date: date
    end_date: date
    priority: int
    rates: tuple[SeasonRate, ...]
    is_active: bool = True

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "name": self.name,
            "start_date": self.start_date,
            "end_date": self.end_date,
            "priority": self.priority,
            "is_active": self.is_active,
            "rates": {str(rate.room_type_id): rate.price_per_night for rate in self.rates},
        }


@dataclass(frozen=True, slots=True)
class Season:
    id: int
    name: str
    start_date: date
    end_date: date
    priority: int
    rates: tuple[SeasonRate, ...]
    is_active: bool

    def values(self) -> SeasonValues:
        return SeasonValues(
            name=self.name,
            start_date=self.start_date,
            end_date=self.end_date,
            priority=self.priority,
            rates=self.rates,
            is_active=self.is_active,
        )

    def covers(self, night: date) -> bool:
        """True when `night` is between the first and the last day, both included."""
        return self.start_date <= night <= self.end_date

    def overlaps(self, other: Season) -> bool:
        return self.start_date <= other.end_date and other.start_date <= self.end_date

    def price_for(self, room_type_id: int) -> Decimal | None:
        return next(
            (rate.price_per_night for rate in self.rates if rate.room_type_id == room_type_id),
            None,
        )


def overlapping_seasons(season: Season, others: list[Season]) -> list[Season]:
    """The other active seasons whose dates cross `season`'s. An inactive season overlaps nothing.

    Dates only: an overlap is a warning, because two seasons may price different room types.
    """
    if not season.is_active:
        return []
    return [
        other
        for other in others
        if other.id != season.id and other.is_active and season.overlaps(other)
    ]
