from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from backend.domain.enums import IdDocumentType, ReservationStatus, RoomCategory
from backend.domain.errors import FieldValidationError
from backend.domain.realtime import RealtimeEvent
from backend.domain.reservations import (
    BalanceDueError,
    CheckInNotAllowedError,
    CheckInTooEarlyError,
    IdDocument,
    additional_persons,
    ensure_can_check_in,
    validated_arrival,
)
from backend.domain.room_types import RoomType

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
DOUBLE = RoomType(
    id=1,
    name="Doble",
    category=RoomCategory.ROOM,
    description=None,
    included_capacity=2,
    max_capacity=4,
    base_price=Decimal(800),
    extra_person_price=Decimal(150),
    is_active=True,
)


@pytest.mark.parametrize(
    ("guests", "already_billed", "expected"),
    [(2, 0, 0), (3, 0, 1), (4, 0, 2), (3, 1, 0), (4, 1, 1), (1, 0, 0), (1, 2, 0)],
)
def test_only_the_people_not_covered_yet_are_charged(guests, already_billed, expected):
    assert additional_persons(DOUBLE, guests, already_billed) == expected


def test_only_confirmed_reservations_check_in_from_the_check_in_day():
    today = date(2026, 1, 1)
    ensure_can_check_in(ReservationStatus.CONFIRMED, today, today)
    ensure_can_check_in(ReservationStatus.CONFIRMED, date(2025, 12, 30), today)
    with pytest.raises(CheckInTooEarlyError):
        ensure_can_check_in(ReservationStatus.CONFIRMED, date(2026, 1, 2), today)
    for status in ReservationStatus:
        if status is not ReservationStatus.CONFIRMED:
            with pytest.raises(CheckInNotAllowedError):
                ensure_can_check_in(status, today, today)


def test_the_arrival_is_now_by_default_never_future_nor_before_the_check_in_day():
    day = date(2026, 1, 1)
    assert validated_arrival(None, NOW, "America/Mexico_City", day) == NOW
    earlier = datetime(2026, 1, 1, 7, 0, tzinfo=UTC)
    assert validated_arrival(earlier, NOW, "America/Mexico_City", day) == earlier
    with pytest.raises(FieldValidationError):
        validated_arrival(datetime(2026, 1, 1, 9, 0, tzinfo=UTC), NOW, "America/Mexico_City", day)
    with pytest.raises(FieldValidationError):
        validated_arrival(datetime(2025, 12, 31, 7, 0, tzinfo=UTC), NOW, "America/Mexico_City", day)


def test_the_identification_number_is_trimmed_required_and_limited():
    assert IdDocument.validated(IdDocumentType.INE, "  ABC1  ").number == "ABC1"
    with pytest.raises(FieldValidationError):
        IdDocument.validated(IdDocumentType.INE, "   ")
    with pytest.raises(FieldValidationError):
        IdDocument.validated(IdDocumentType.PASSPORT, "9" * 41)


def test_balance_due_is_a_409_with_the_amount():
    error = BalanceDueError(Decimal("450.00"))
    assert (error.code, error.details) == ("balance_due", {"balance_due": "450.00"})


def test_realtime_events_name_the_hotel_and_the_record():
    event = RealtimeEvent.reservation_changed(7, 44, ReservationStatus.IN_HOUSE)
    assert (event.name.value, event.hotel_id, event.entity_id, event.status) == (
        "reservation.changed",
        7,
        44,
        "in_house",
    )
