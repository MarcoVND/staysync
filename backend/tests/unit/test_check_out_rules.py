"""HU-20: the rules of the check-out and of the late check-out suggestion."""

from datetime import UTC, date, datetime, time
from decimal import Decimal

import pytest

from backend.domain.enums import ReservationStatus
from backend.domain.extra_charges import ExtraCharge
from backend.domain.reservations import (
    BalanceDueError,
    CheckOutBalanceDueError,
    CheckOutNotAllowedError,
    ReservationAction,
    allowed_actions,
    ensure_can_check_out,
    is_late_check_out,
    late_checkout_suggestion,
)

LATE_CHECKOUT = ExtraCharge(
    id=9,
    name="Salida tardía",
    suggested_amount=Decimal(300),
    system_code="late_checkout",
    is_active=True,
)
NOON = time(12, 0)
DEPARTURE = date(2026, 1, 10)
MEXICO = "America/Mexico_City"  # UTC-6 in January
TOKYO = "Asia/Tokyo"  # UTC+9


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=UTC)


def suggestion(**changes: object):
    values: dict[str, object] = {
        "status": ReservationStatus.IN_HOUSE,
        "charge_type": LATE_CHECKOUT,
        "charged_type_ids": set(),
        "now": at(10, 18, 1),
        "check_out_date": DEPARTURE,
        "check_out_time": NOON,
        "timezone_name": MEXICO,
    }
    return late_checkout_suggestion(**(values | changes))  # type: ignore[arg-type]


# --- Transition and balance ---


def test_only_a_reservation_in_house_with_a_zero_balance_checks_out():
    ensure_can_check_out(ReservationStatus.IN_HOUSE, Decimal("0.00"))
    for status in ReservationStatus:
        if status is not ReservationStatus.IN_HOUSE:
            assert ReservationAction.CHECK_OUT not in allowed_actions(status)
            with pytest.raises(CheckOutNotAllowedError):
                ensure_can_check_out(status, Decimal(0))


@pytest.mark.parametrize("balance", [Decimal("0.01"), Decimal("1500.00"), Decimal("-5.00")])
def test_a_balance_different_from_zero_is_refused_with_the_balance(balance: Decimal):
    with pytest.raises(CheckOutBalanceDueError) as refusal:
        ensure_can_check_out(ReservationStatus.IN_HOUSE, balance)

    error = refusal.value
    assert isinstance(error, BalanceDueError)
    assert error.code == "balance_due"
    assert error.details == {"balance_due": str(balance)}
    assert "check-out" in error.message


def test_the_refusal_of_a_status_is_in_spanish_and_carries_it():
    error = CheckOutNotAllowedError(ReservationStatus.CONFIRMED)

    assert error.code == "check_out_not_allowed"
    assert "«Confirmada»" in error.message
    assert error.details == {"status": "confirmed"}


# --- Late check-out ---


@pytest.mark.parametrize(
    ("now", "timezone", "expected"),
    [
        (at(10, 17, 59), MEXICO, False),  # 11:59 of the departure day
        (at(10, 18, 0), MEXICO, False),  # 12:00 sharp is still on time
        (at(10, 18, 1), MEXICO, True),  # 12:01
        (at(10, 6, 0), MEXICO, False),  # 00:00 of the departure day
        (at(11, 6, 0), MEXICO, True),  # the day after, at midnight
        (at(9, 20, 0), MEXICO, False),  # the day before
        (at(10, 2, 59), TOKYO, False),  # 11:59 in Tokyo
        (at(10, 3, 1), TOKYO, True),  # 12:01 in Tokyo
        (at(10, 18, 1), "Pacific/Honolulu", False),  # 08:01 in Honolulu
        (at(10, 22, 1), "Pacific/Honolulu", True),  # 12:01 in Honolulu
    ],
)
def test_a_check_out_is_late_after_the_check_out_time_on_the_clock_of_the_hotel(
    now: datetime, timezone: str, expected: bool
):
    assert is_late_check_out(now, DEPARTURE, NOON, timezone) is expected


def test_the_check_out_time_of_the_hotel_is_the_one_used():
    assert is_late_check_out(at(10, 18, 1), DEPARTURE, time(12, 0), MEXICO) is True
    assert is_late_check_out(at(10, 18, 1), DEPARTURE, time(12, 30), MEXICO) is False


def test_the_suggestion_is_the_catalog_charge_with_its_suggested_amount():
    found = suggestion()

    assert found is not None
    assert (found.extra_charge_type_id, found.name, found.suggested_amount) == (
        9,
        "Salida tardía",
        Decimal(300),
    )


def test_there_is_no_suggestion_on_time():
    assert suggestion(now=at(10, 17, 59)) is None


def test_there_is_always_a_suggestion_once_the_departure_day_passed():
    assert suggestion(now=at(11, 7, 0), check_out_time=time(23, 59)) is not None


def test_there_is_no_suggestion_when_the_charge_is_missing_inactive_or_already_charged():
    inactive = ExtraCharge(9, "Salida tardía", Decimal(300), "late_checkout", False)

    assert suggestion(charge_type=None) is None
    assert suggestion(charge_type=inactive) is None
    assert suggestion(charged_type_ids={None, 3, 9}) is None
    assert suggestion(charged_type_ids={None, 3}) is not None


@pytest.mark.parametrize(
    "status", [s for s in ReservationStatus if s is not ReservationStatus.IN_HOUSE]
)
def test_only_a_stay_in_progress_gets_a_suggestion(status: ReservationStatus):
    assert suggestion(status=status) is None
