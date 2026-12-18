"""HU-45: «today» of the hotel and the use case of the home screen, with fakes."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from backend.application.panel import GetDailyPanel
from backend.domain.cash import CashShift, CashShiftSummary
from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.panel import (
    DailyPanel,
    PanelReservation,
    counts_for_every_status,
    hold_alert_deadline,
    hotel_today,
)
from tests.unit.fakes import FakeClock

MEXICO = "America/Mexico_City"  # UTC-6 in winter, no daylight saving time since 2022
TOKYO = "Asia/Tokyo"  # UTC+9
AUCKLAND = "Pacific/Auckland"  # UTC+13 in January


@pytest.mark.parametrize(
    ("moment", "timezone", "expected"),
    [
        # 05:59 UTC is 23:59 of the day before in Mexico City; 06:00 UTC is already the new day.
        (datetime(2026, 3, 10, 5, 59, tzinfo=UTC), MEXICO, date(2026, 3, 9)),
        (datetime(2026, 3, 10, 6, 0, tzinfo=UTC), MEXICO, date(2026, 3, 10)),
        # 14:59 UTC is 23:59 in Tokyo; 15:00 UTC is midnight of the next day there.
        (datetime(2026, 3, 10, 14, 59, tzinfo=UTC), TOKYO, date(2026, 3, 10)),
        (datetime(2026, 3, 10, 15, 0, tzinfo=UTC), TOKYO, date(2026, 3, 11)),
        (datetime(2026, 1, 9, 11, 0, tzinfo=UTC), AUCKLAND, date(2026, 1, 10)),
        (datetime(2026, 3, 10, 12, 0, tzinfo=UTC), "UTC", date(2026, 3, 10)),
    ],
)
def test_today_is_the_day_of_the_hotel_not_the_one_of_the_server(moment, timezone, expected):
    assert hotel_today(moment, timezone) == expected


def test_today_follows_a_local_moment_given_in_another_zone():
    late_in_tokyo = datetime(2026, 3, 10, 23, 30, tzinfo=ZoneInfo(TOKYO))

    assert hotel_today(late_in_tokyo, MEXICO) == date(2026, 3, 10)
    assert hotel_today(late_in_tokyo, TOKYO) == date(2026, 3, 10)
    assert hotel_today(late_in_tokyo + timedelta(minutes=31), TOKYO) == date(2026, 3, 11)


def test_the_hold_alert_reaches_the_end_of_the_hotel_day():
    now = datetime(2026, 3, 10, 18, 0, tzinfo=UTC)  # 12:00 in Mexico City

    assert hold_alert_deadline(now, MEXICO) == datetime(2026, 3, 11, 6, 0, tzinfo=UTC)


def test_the_hold_alert_covers_a_few_hours_even_close_to_midnight():
    now = datetime(2026, 3, 11, 5, 0, tzinfo=UTC)  # 23:00 in Mexico City

    assert hold_alert_deadline(now, MEXICO) == now + timedelta(hours=6)


def test_there_is_a_count_for_every_room_status_even_without_rooms():
    counts = counts_for_every_status({RoomStatus.DIRTY: 2, RoomStatus.AVAILABLE: 5})

    assert [(c.status, c.count) for c in counts] == [
        (RoomStatus.AVAILABLE, 5),
        (RoomStatus.OCCUPIED, 0),
        (RoomStatus.DIRTY, 2),
        (RoomStatus.CLEANING, 0),
        (RoomStatus.OUT_OF_SERVICE, 0),
    ]


def reservation(reservation_id: int = 1) -> PanelReservation:
    return PanelReservation(
        id=reservation_id,
        folio=f"R-{reservation_id:04d}",
        status=ReservationStatus.CONFIRMED,
        guest_name="Lucía Pérez",
        room_codes=("101",),
        guests_count=2,
        check_in_date=date(2026, 3, 10),
        check_out_date=date(2026, 3, 12),
        balance_due=Decimal("500.00"),
        hold_expires_at=None,
    )


class RecordingReader:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def arrivals_on(self, day, location_id):
        self.calls.append(("arrivals", day, location_id))
        return [reservation(1)]

    async def departures_on(self, day, location_id):
        self.calls.append(("departures", day, location_id))
        return [reservation(2)]

    async def overdue_arrivals_before(self, day, location_id):
        self.calls.append(("overdue", day, location_id))
        return [reservation(3)]

    async def holds_ending_before(self, deadline, location_id):
        self.calls.append(("holds", deadline, location_id))
        return [reservation(4)]

    async def count_rooms_by_status(self, location_id):
        self.calls.append(("rooms", location_id))
        return {RoomStatus.OCCUPIED: 3}


class FakePolicies:
    def __init__(self, timezone: str | None) -> None:
        self._timezone = timezone

    async def get(self):
        if self._timezone is None:
            return None
        return SimpleNamespace(values=SimpleNamespace(timezone=self._timezone))


SHIFT = CashShift(
    id=9,
    user_id=7,
    location_id=2,
    location_name="Centro",
    opening_float=Decimal("500.00"),
    opened_at=datetime(2026, 3, 10, 14, 0, tzinfo=UTC),
)


class FakeShifts:
    def __init__(self, shift: CashShift | None) -> None:
        self._shift = shift

    async def get_open_by_user(self, user_id: int):
        return self._shift if self._shift and self._shift.user_id == user_id else None


class FakeShiftReader:
    async def get_summary(self, shift_id: int):
        return CashShiftSummary(
            opening_float=Decimal("500.00"),
            cash_total=Decimal("300.00"),
            transfer_total=Decimal("100.00"),
            terminal_total=Decimal("50.00"),
            expected_cash=Decimal("800.00"),
            counted_cash=None,
            cash_difference=None,
        )


def build_use_case(
    now: datetime, timezone: str | None = MEXICO, shift: CashShift | None = SHIFT
) -> tuple[GetDailyPanel, RecordingReader]:
    reader = RecordingReader()
    use_case = GetDailyPanel(
        reader, FakePolicies(timezone), FakeShifts(shift), FakeShiftReader(), FakeClock(now)
    )
    return use_case, reader


async def test_the_panel_asks_every_section_with_the_day_of_the_hotel():
    use_case, reader = build_use_case(datetime(2026, 3, 10, 5, 30, tzinfo=UTC))  # still the 9th

    panel = await use_case.execute(user_id=7, location_id=2)

    assert isinstance(panel, DailyPanel)
    assert panel.date == date(2026, 3, 9)
    assert ("arrivals", date(2026, 3, 9), 2) in reader.calls
    assert ("departures", date(2026, 3, 9), 2) in reader.calls
    assert ("overdue", date(2026, 3, 9), 2) in reader.calls
    assert ("rooms", 2) in reader.calls
    assert [r.id for r in panel.arrivals] == [1]
    assert [r.id for r in panel.departures] == [2]
    assert [r.id for r in panel.overdue_arrivals] == [3]
    assert [r.id for r in panel.expiring_holds] == [4]
    assert [(c.status, c.count) for c in panel.room_status_counts][1] == (RoomStatus.OCCUPIED, 3)


async def test_the_day_changes_with_the_time_zone_of_the_hotel():
    now = datetime(
        2026, 3, 10, 20, 0, tzinfo=UTC
    )  # 14:00 in Mexico City, 05:00 of the 11th in Tokyo
    mexico, _ = build_use_case(now, MEXICO)
    tokyo, _ = build_use_case(now, TOKYO)

    assert (await mexico.execute(7)).date == date(2026, 3, 10)
    assert (await tokyo.execute(7)).date == date(2026, 3, 11)


async def test_without_policies_the_default_time_zone_is_used():
    use_case, _ = build_use_case(datetime(2026, 3, 10, 5, 30, tzinfo=UTC), timezone=None)

    assert (await use_case.execute(7)).date == date(2026, 3, 9)


async def test_the_shift_of_the_user_comes_with_the_expected_cash_and_the_total_collected():
    use_case, _ = build_use_case(datetime(2026, 3, 10, 18, 0, tzinfo=UTC))

    shift = (await use_case.execute(7)).my_cash_shift

    assert shift is not None
    assert (shift.shift_id, shift.location_name) == (9, "Centro")
    assert shift.expected_cash == Decimal("800.00")
    assert shift.total_collected == Decimal("450.00")


async def test_another_user_has_no_shift_in_their_panel():
    use_case, _ = build_use_case(datetime(2026, 3, 10, 18, 0, tzinfo=UTC), shift=replace(SHIFT))

    assert (await use_case.execute(user_id=8)).my_cash_shift is None
