import pytest

from backend.domain.enums import HotelStatus
from backend.domain.hotels import can_change_hotel_status

T, A, S, C = HotelStatus.TRIAL, HotelStatus.ACTIVE, HotelStatus.SUSPENDED, HotelStatus.CANCELLED


@pytest.mark.parametrize(("current", "target"), [(T, S), (T, C), (A, S), (A, C), (S, A), (S, C)])
def test_allowed_changes(current: HotelStatus, target: HotelStatus) -> None:
    assert can_change_hotel_status(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [(T, A), (A, T), (S, T), (S, S), (A, A), (C, A), (C, S), (C, T), (C, C)],
)
def test_forbidden_changes(current: HotelStatus, target: HotelStatus) -> None:
    assert not can_change_hotel_status(current, target)
