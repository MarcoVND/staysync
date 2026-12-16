from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from backend.domain.room_types import RoomType
from backend.domain.seasons.season import Season


@dataclass(frozen=True, slots=True)
class NightlyRate:
    """The price of one night and where it comes from (`season_id` is `None` for the base price)."""

    night: date
    price: Decimal
    season_id: int | None


def applicable_season(room_type: RoomType, seasons: Sequence[Season], night: date) -> Season | None:
    """The season that prices `room_type` on `night`, or `None` when the base price applies.

    A season applies if it is active, covers the night (both ends included) and has a price for
    the type. Several can apply: the highest priority wins; a tie goes to the season that started
    most recently, then to the lowest id, so the answer never depends on the order of `seasons`.
    """
    candidates = [
        season
        for season in seasons
        if season.is_active and season.covers(night) and season.price_for(room_type.id) is not None
    ]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda season: (season.priority, season.start_date.toordinal(), -season.id),
    )


def nightly_rate(room_type: RoomType, seasons: Sequence[Season], night: date) -> NightlyRate:
    """What `room_type` costs for the night of `night`: the season's price, else the base price."""
    season = applicable_season(room_type, seasons, night)
    price = season.price_for(room_type.id) if season is not None else None
    if season is None or price is None:
        return NightlyRate(night, room_type.base_price, None)
    return NightlyRate(night, price, season.id)


def extra_person_cost(room_type: RoomType, seasons: Sequence[Season], night: date) -> Decimal:
    """The cost of each person above the included capacity on `night`.

    Seasons do not price extra people (`season_rates` only holds the price per night), so the cost
    is the type's own. The signature already takes the night and the seasons: the day a season can
    change it, callers do not change.
    """
    del seasons, night
    return room_type.extra_person_price
