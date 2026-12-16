"""HU-10: the rate service. Which price applies to a room type on a night."""

from datetime import date
from decimal import Decimal

from backend.domain.enums import RoomCategory
from backend.domain.room_types import RoomType
from backend.domain.seasons import (
    Season,
    SeasonRate,
    applicable_season,
    extra_person_cost,
    nightly_rate,
    overlapping_seasons,
)

DOUBLE = RoomType(
    id=1,
    name="Doble",
    category=RoomCategory.ROOM,
    description=None,
    included_capacity=2,
    max_capacity=4,
    base_price=Decimal("800.00"),
    extra_person_price=Decimal("150.00"),
    is_active=True,
)
SUITE_ID = 2


def season(
    season_id: int,
    start: date,
    end: date,
    price: str | None = "1000.00",
    *,
    priority: int = 0,
    is_active: bool = True,
    room_type_id: int = DOUBLE.id,
) -> Season:
    rates = (SeasonRate(room_type_id, Decimal(price)),) if price is not None else ()
    return Season(season_id, f"Temporada {season_id}", start, end, priority, rates, is_active)


EASTER = season(1, date(2026, 3, 29), date(2026, 4, 5), "1200.00")


def test_a_night_without_a_season_costs_the_base_price():
    rate = nightly_rate(DOUBLE, [EASTER], date(2026, 6, 1))

    assert (rate.price, rate.season_id) == (Decimal("800.00"), None)
    assert nightly_rate(DOUBLE, [], date(2026, 6, 1)).price == Decimal("800.00")


def test_a_night_inside_one_season_costs_the_price_of_the_season():
    rate = nightly_rate(DOUBLE, [EASTER], date(2026, 4, 1))

    assert (rate.price, rate.season_id) == (Decimal("1200.00"), 1)


def test_the_first_and_the_last_day_of_the_season_belong_to_it():
    assert nightly_rate(DOUBLE, [EASTER], date(2026, 3, 29)).season_id == 1
    assert nightly_rate(DOUBLE, [EASTER], date(2026, 4, 5)).season_id == 1


def test_the_days_next_to_the_season_use_the_base_price():
    assert nightly_rate(DOUBLE, [EASTER], date(2026, 3, 28)).season_id is None
    assert nightly_rate(DOUBLE, [EASTER], date(2026, 4, 6)).season_id is None


def test_a_one_day_season_applies_to_that_day_only():
    new_year = season(2, date(2026, 12, 31), date(2026, 12, 31), "2000.00")

    assert nightly_rate(DOUBLE, [new_year], date(2026, 12, 31)).price == Decimal("2000.00")
    assert nightly_rate(DOUBLE, [new_year], date(2027, 1, 1)).season_id is None


def test_with_two_overlapping_seasons_the_higher_priority_wins():
    summer = season(2, date(2026, 3, 1), date(2026, 8, 31), "900.00", priority=1)
    high = season(3, date(2026, 3, 29), date(2026, 4, 5), "1500.00", priority=5)

    for seasons in ([summer, high], [high, summer]):  # the order of the list does not matter
        assert nightly_rate(DOUBLE, seasons, date(2026, 4, 1)).season_id == 3
        assert nightly_rate(DOUBLE, seasons, date(2026, 5, 1)).season_id == 2


def test_a_tie_in_priority_goes_to_the_season_that_started_last():
    early = season(1, date(2026, 3, 1), date(2026, 4, 30), "900.00", priority=2)
    late = season(2, date(2026, 4, 1), date(2026, 4, 30), "1100.00", priority=2)

    assert nightly_rate(DOUBLE, [early, late], date(2026, 4, 10)).season_id == 2
    assert nightly_rate(DOUBLE, [late, early], date(2026, 4, 10)).season_id == 2


def test_a_tie_in_priority_and_start_goes_to_the_lowest_id():
    first = season(4, date(2026, 4, 1), date(2026, 4, 30), "900.00", priority=2)
    second = season(7, date(2026, 4, 1), date(2026, 4, 20), "1100.00", priority=2)

    assert nightly_rate(DOUBLE, [second, first], date(2026, 4, 10)).season_id == 4


def test_an_inactive_season_is_ignored():
    closed = season(2, date(2026, 3, 1), date(2026, 4, 30), "5000.00", priority=9, is_active=False)

    rate = nightly_rate(DOUBLE, [closed, EASTER], date(2026, 4, 1))

    assert rate.season_id == 1


def test_a_season_without_a_price_for_the_type_uses_the_base_price():
    only_suite = season(2, date(2026, 3, 1), date(2026, 4, 30), "5000.00", room_type_id=SUITE_ID)
    no_rates = season(3, date(2026, 3, 1), date(2026, 4, 30), None, priority=9)

    rate = nightly_rate(DOUBLE, [only_suite, no_rates], date(2026, 4, 1))

    assert (rate.price, rate.season_id) == (Decimal("800.00"), None)


def test_a_higher_priority_season_that_does_not_price_the_type_does_not_hide_a_lower_one():
    unpriced = season(2, date(2026, 3, 1), date(2026, 4, 30), None, priority=9)

    assert nightly_rate(DOUBLE, [EASTER, unpriced], date(2026, 4, 1)).season_id == 1


def test_the_applicable_season_is_none_when_the_base_price_applies():
    assert applicable_season(DOUBLE, [EASTER], date(2026, 1, 1)) is None


def test_the_extra_person_cost_is_the_one_of_the_room_type_every_night():
    assert extra_person_cost(DOUBLE, [EASTER], date(2026, 4, 1)) == Decimal("150.00")
    assert extra_person_cost(DOUBLE, [], date(2026, 6, 1)) == Decimal("150.00")


# --- Overlaps ---


def test_two_seasons_that_share_a_day_overlap():
    other = season(2, date(2026, 4, 5), date(2026, 4, 20))

    assert overlapping_seasons(EASTER, [EASTER, other]) == [other]
    assert overlapping_seasons(other, [EASTER, other]) == [EASTER]


def test_seasons_on_consecutive_days_do_not_overlap():
    other = season(2, date(2026, 4, 6), date(2026, 4, 20))

    assert overlapping_seasons(EASTER, [EASTER, other]) == []


def test_an_inactive_season_neither_overlaps_nor_is_overlapped():
    closed = season(2, date(2026, 3, 1), date(2026, 4, 30), is_active=False)

    assert overlapping_seasons(EASTER, [EASTER, closed]) == []
    assert overlapping_seasons(closed, [EASTER, closed]) == []
