"""What the front desk sees on the home screen: the day of the hotel at a glance (HU-45)."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from backend.domain.enums import ReservationStatus, RoomStatus

# Each section is a list to work through, not a report: a safety cap keeps the answer small.
PANEL_SECTION_LIMIT = 200
# A hold that ends within these hours is shown even when it ends tomorrow: it is the next thing to chase.
HOLD_ALERT_MINIMUM_HOURS = 6


@dataclass(frozen=True, slots=True)
class PanelReservation:
    """One reservation of a section: who, where, how many people and what is still owed."""

    id: int
    folio: str
    status: ReservationStatus
    guest_name: str
    room_codes: tuple[str, ...]
    guests_count: int
    check_in_date: date
    check_out_date: date
    balance_due: Decimal
    hold_expires_at: datetime | None


@dataclass(frozen=True, slots=True)
class RoomStatusCount:
    status: RoomStatus
    count: int


@dataclass(frozen=True, slots=True)
class PanelCashShift:
    """The open shift of the user with the two figures that matter during the day (`v_cash_shift_summary`)."""

    shift_id: int
    location_id: int
    location_name: str
    opened_at: datetime
    expected_cash: Decimal
    total_collected: Decimal


@dataclass(frozen=True, slots=True)
class DailyPanel:
    date: date
    arrivals: tuple[PanelReservation, ...]
    departures: tuple[PanelReservation, ...]
    expiring_holds: tuple[PanelReservation, ...]
    overdue_arrivals: tuple[PanelReservation, ...]
    room_status_counts: tuple[RoomStatusCount, ...]
    my_cash_shift: PanelCashShift | None


def hotel_today(now: datetime, timezone_name: str) -> date:
    """The calendar day it is at the hotel at `now` (an aware datetime), not the one of the server."""
    return now.astimezone(ZoneInfo(timezone_name)).date()


def hold_alert_deadline(now: datetime, timezone_name: str) -> datetime:
    """Holds that end before this moment are about to expire: the rest of the hotel day, at least a few hours."""
    zone = ZoneInfo(timezone_name)
    tomorrow = hotel_today(now, timezone_name) + timedelta(days=1)
    end_of_day = datetime.combine(tomorrow, time.min, tzinfo=zone)
    return max(end_of_day, now + timedelta(hours=HOLD_ALERT_MINIMUM_HOURS))


def counts_for_every_status(counted: dict[RoomStatus, int]) -> tuple[RoomStatusCount, ...]:
    """One entry per room status, in the order of the enum, with zero for the ones without rooms."""
    return tuple(RoomStatusCount(status, counted.get(status, 0)) for status in RoomStatus)
