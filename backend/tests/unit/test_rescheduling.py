"""HU-17: the deadline of the validity and the dates a reservation may be rescheduled to."""

from datetime import UTC, date, datetime

import pytest

from backend.domain.availability import StayRange
from backend.domain.enums import ReservationStatus, ValidityUnit
from backend.domain.reservations import (
    OutsideValidityError,
    ReschedulingWindow,
    ReservationNotReschedulableError,
    ensure_can_reschedule,
    rescheduling_window,
    validity_deadline,
)

MEXICO = "America/Mexico_City"  # UTC-6 all year since 2022
CANCUN = "America/Cancun"  # UTC-5


def stay(check_in: date, check_out: date) -> StayRange:
    return StayRange.validated(check_in, check_out)


@pytest.mark.parametrize(
    ("confirmed", "value", "unit", "expected"),
    [
        (datetime(2026, 1, 1, 12, tzinfo=UTC), 10, ValidityUnit.DAY, date(2026, 1, 11)),
        (datetime(2026, 1, 1, 12, tzinfo=UTC), 3, ValidityUnit.MONTH, date(2026, 4, 1)),
        (datetime(2026, 11, 30, 12, tzinfo=UTC), 3, ValidityUnit.MONTH, date(2027, 2, 28)),
        (datetime(2026, 1, 31, 12, tzinfo=UTC), 1, ValidityUnit.MONTH, date(2026, 2, 28)),
        (datetime(2028, 1, 31, 12, tzinfo=UTC), 1, ValidityUnit.MONTH, date(2028, 2, 29)),
        (datetime(2026, 5, 15, 12, tzinfo=UTC), 12, ValidityUnit.MONTH, date(2027, 5, 15)),
    ],
)
def test_the_deadline_adds_days_or_calendar_months_to_the_day_of_the_confirmation(
    confirmed: datetime, value: int, unit: ValidityUnit, expected: date
):
    assert validity_deadline(confirmed, value, unit, MEXICO) == expected


def test_the_day_of_the_confirmation_is_the_one_of_the_hotel_not_the_utc_one():
    confirmed = datetime(2026, 1, 1, 3, tzinfo=UTC)  # still December 31 in Mexico City

    assert validity_deadline(confirmed, 10, ValidityUnit.DAY, MEXICO) == date(2026, 1, 10)
    assert validity_deadline(confirmed, 10, ValidityUnit.DAY, "UTC") == date(2026, 1, 11)
    # 03:00 UTC is 22:00 on December 31 in Cancun too, but 06:00 UTC is January 1 there and not in Mexico City.
    later = datetime(2026, 1, 1, 5, 30, tzinfo=UTC)
    assert validity_deadline(later, 1, ValidityUnit.DAY, MEXICO) == date(2026, 1, 1)
    assert validity_deadline(later, 1, ValidityUnit.DAY, CANCUN) == date(2026, 1, 2)


def window(today: date = date(2026, 2, 1), deadline: date = date(2026, 4, 1)) -> ReschedulingWindow:
    return ReschedulingWindow(datetime(2026, 1, 1, 12, tzinfo=UTC), deadline, today)


def test_today_is_the_earliest_check_in_and_the_day_after_the_deadline_the_latest_check_out():
    assert window().earliest_check_in == date(2026, 2, 1)
    assert window().latest_check_out == date(2026, 4, 2)


@pytest.mark.parametrize(
    ("check_in", "check_out", "allowed"),
    [
        (date(2026, 2, 1), date(2026, 2, 3), True),  # starting today
        (date(2026, 3, 30), date(2026, 4, 2), True),  # the last night is the deadline
        (date(2026, 4, 1), date(2026, 4, 2), True),  # only the deadline night
        (date(2026, 3, 30), date(2026, 4, 3), False),  # one night past the deadline
        (date(2026, 4, 2), date(2026, 4, 4), False),
        (date(2026, 1, 31), date(2026, 2, 2), False),  # starting yesterday
    ],
)
def test_every_night_must_be_between_today_and_the_deadline(
    check_in: date, check_out: date, allowed: bool
):
    assert window().allows(stay(check_in, check_out)) is allowed
    if not allowed:
        with pytest.raises(OutsideValidityError):
            window().ensure_allows(stay(check_in, check_out))


def test_once_today_is_past_the_deadline_no_dates_are_allowed():
    expired = window(today=date(2026, 4, 2))

    assert expired.is_expired is True
    assert window(today=date(2026, 4, 1)).is_expired is False
    assert expired.allows(stay(date(2026, 4, 2), date(2026, 4, 3))) is False
    with pytest.raises(OutsideValidityError) as error:
        expired.ensure_allows(stay(date(2026, 4, 2), date(2026, 4, 3)))
    assert "terminó el 1 de abril de 2026" in error.value.message


def test_the_message_of_a_stay_out_of_range_names_the_limits():
    with pytest.raises(OutsideValidityError) as error:
        window().ensure_allows(stay(date(2026, 4, 1), date(2026, 4, 5)))

    assert "1 de febrero de 2026" in error.value.message
    assert "2 de abril de 2026" in error.value.message


def test_the_window_uses_today_in_the_time_zone_of_the_hotel():
    now = datetime(2026, 2, 1, 3, tzinfo=UTC)  # still January 31 in Mexico City
    confirmed = datetime(2026, 1, 1, 12, tzinfo=UTC)

    result = rescheduling_window(confirmed, 3, ValidityUnit.MONTH, MEXICO, now)

    assert (result.today, result.deadline) == (date(2026, 1, 31), date(2026, 4, 1))


def test_only_a_confirmed_reservation_can_be_rescheduled():
    ensure_can_reschedule(ReservationStatus.CONFIRMED)
    for status in set(ReservationStatus) - {ReservationStatus.CONFIRMED}:
        with pytest.raises(ReservationNotReschedulableError):
            ensure_can_reschedule(status)
