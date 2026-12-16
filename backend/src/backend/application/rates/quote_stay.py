from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from backend.application.shared.require_found import require_found
from backend.domain.errors import FieldValidationError
from backend.domain.ports import RoomTypeRepository, SeasonRepository
from backend.domain.room_types import RoomType
from backend.domain.seasons import Season, extra_person_cost, nightly_rate

MAX_QUOTED_NIGHTS = 366
CHECK_OUT_AFTER_CHECK_IN_MESSAGE = "La salida debe ser posterior a la entrada"
STAY_TOO_LONG_MESSAGE = f"La estancia no puede pasar de {MAX_QUOTED_NIGHTS} noches"
GUESTS_MIN_MESSAGE = "Debe haber al menos una persona"
GUESTS_ABOVE_CAPACITY_MESSAGE = "Las personas rebasan la capacidad máxima del tipo"
ROOM_TYPE_UNAVAILABLE_MESSAGE = "El tipo de habitación está desactivado"


@dataclass(frozen=True, slots=True)
class QuotedNight:
    """What one night of the stay costs, with where the price comes from.

    `room_rate` is the season's price or the base price (`season_id` is `None`); the extra people
    pay `extra_person_rate` each.
    """

    night: date
    room_rate: Decimal
    season_id: int | None
    season_name: str | None
    extra_persons: int
    extra_person_rate: Decimal

    @property
    def total(self) -> Decimal:
        return self.room_rate + self.extra_persons * self.extra_person_rate


@dataclass(frozen=True, slots=True)
class StayQuote:
    room_type_id: int
    check_in: date
    check_out: date
    guests: int
    nights: tuple[QuotedNight, ...]

    @property
    def total(self) -> Decimal:
        return sum((night.total for night in self.nights), Decimal(0))

    @property
    def average_night_total(self) -> Decimal:
        """What a night costs on average (people included), to the cent: for stays that cross a season."""
        return (self.total / len(self.nights)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def build_stay_quote(
    room_type: RoomType,
    seasons: Sequence[Season],
    check_in: date,
    check_out: date,
    guests: int,
) -> StayQuote:
    """Price every night of `[check_in, check_out)` with already loaded seasons: no database access.

    The rule shared by the quote and by the availability search, which loads the seasons once and
    prices every room type with them. The caller has validated the dates and the guests.
    """
    season_names = {season.id: season.name for season in seasons}
    extra_persons = max(0, guests - room_type.included_capacity)
    nights = []
    for offset in range((check_out - check_in).days):
        night = check_in + timedelta(days=offset)
        rate = nightly_rate(room_type, seasons, night)
        nights.append(
            QuotedNight(
                night=night,
                room_rate=rate.price,
                season_id=rate.season_id,
                season_name=season_names.get(rate.season_id) if rate.season_id else None,
                extra_persons=extra_persons,
                extra_person_rate=extra_person_cost(room_type, seasons, night),
            )
        )
    return StayQuote(room_type.id, check_in, check_out, guests, tuple(nights))


class QuoteStay:
    """The price of every night of a stay in a room type (HU-10): the query HU-12 and HU-13 reuse.

    Each night uses the rate in force on that date, so a stay that crosses into a season is priced
    night by night. The stay is `[check_in, check_out)`: the night of the check-out day is not
    charged. Nothing is saved; a reservation freezes these prices in `reservation_room_nights`.
    """

    def __init__(self, room_types: RoomTypeRepository, seasons: SeasonRepository) -> None:
        self._room_types = room_types
        self._seasons = seasons

    async def execute(
        self, *, room_type_id: int, check_in: date, check_out: date, guests: int
    ) -> StayQuote:
        room_type = require_found("room_type", await self._room_types.get_by_id(room_type_id))
        if not room_type.is_active:
            raise FieldValidationError("room_type_id", ROOM_TYPE_UNAVAILABLE_MESSAGE)
        if check_out <= check_in:
            raise FieldValidationError("check_out", CHECK_OUT_AFTER_CHECK_IN_MESSAGE)
        if (check_out - check_in).days > MAX_QUOTED_NIGHTS:
            raise FieldValidationError("check_out", STAY_TOO_LONG_MESSAGE)
        if guests < 1:
            raise FieldValidationError("guests", GUESTS_MIN_MESSAGE)
        if guests > room_type.max_capacity:
            raise FieldValidationError("guests", GUESTS_ABOVE_CAPACITY_MESSAGE)

        last_night = check_out - timedelta(days=1)
        seasons = await self._seasons.list_active_covering(check_in, last_night)
        return build_stay_quote(room_type, seasons, check_in, check_out, guests)
