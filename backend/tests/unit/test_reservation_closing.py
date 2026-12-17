"""HU-16 without a database: the rules of cancelling and No-show, with the clock and the hotel time zone."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from backend.application.reservations import (
    CancelReservation,
    CancelReservationCommand,
    GetReservation,
    MarkNoShowCommand,
    MarkReservationNoShow,
)
from backend.domain.enums import CancellationType, ReservationStatus
from backend.domain.errors import FieldValidationError
from backend.domain.reservations import (
    NO_SHOW_REASON,
    NoShowNotAllowedError,
    NoShowTooEarlyError,
    ReservationAction,
    ReservationNotCancellableError,
    ReservationRoomDetail,
    ensure_can_cancel,
    ensure_can_mark_no_show,
    hotel_local_date,
)
from tests.unit.fakes import FakeClock, RecordingAuditLog
from tests.unit.policy_fakes import DEFAULT_POLICIES, InMemoryHotelPoliciesRepository
from tests.unit.test_reservation_status import (
    CANCELLED,
    COMPLETED,
    CONFIRMED,
    IN_HOUSE,
    NO_SHOW,
    PENDING,
    LockedAccountPayments,
    OneReservationReader,
    RollbackRepository,
    account,
    detail,
)

CHECK_IN = date(2026, 3, 10)
ARRIVAL_DAY_AT_UTC_NOON = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
# 03:00 UTC of March 10 is still the night of March 9 in Mexico City (UTC-6).
LATE_NIGHT_BEFORE_IN_MEXICO = datetime(2026, 3, 10, 3, 0, tzinfo=UTC)
# 23:00 UTC of March 9 is already March 10 in Auckland (UTC+13).
ARRIVAL_DAY_IN_AUCKLAND = datetime(2026, 3, 9, 23, 0, tzinfo=UTC)


def policies_in(timezone: str) -> InMemoryHotelPoliciesRepository:
    return InMemoryHotelPoliciesRepository(replace(DEFAULT_POLICIES, timezone=timezone))


class ClosingRepository(RollbackRepository):
    def __init__(self) -> None:
        super().__init__()
        self.closed: list[tuple[Any, ...]] = []

    async def close_reservation(self, *args: object) -> tuple[int, ...]:
        self.closed.append(args)
        return (4, 5)


class RecordingNotifier:
    def __init__(self, has_email: bool = True) -> None:
        self.has_email = has_email
        self.cancelled: list[int] = []
        self.order: list[str] = []

    async def notify_cancelled(self, reservation_id: int) -> bool:
        self.cancelled.append(reservation_id)
        self.order.append("notified")
        return self.has_email


# --- Domain rules ---


@pytest.mark.parametrize("status", [PENDING, CONFIRMED])
def test_pending_and_confirmed_can_be_cancelled(status):
    ensure_can_cancel(status)


@pytest.mark.parametrize("status", [IN_HOUSE, COMPLETED, CANCELLED, NO_SHOW])
def test_the_other_statuses_cannot_be_cancelled(status):
    with pytest.raises(ReservationNotCancellableError) as refused:
        ensure_can_cancel(status)

    assert refused.value.code == "reservation_not_cancellable"


def test_no_show_is_allowed_from_the_check_in_day_and_not_before():
    ensure_can_mark_no_show(CONFIRMED, CHECK_IN, date(2026, 3, 10))
    ensure_can_mark_no_show(CONFIRMED, CHECK_IN, date(2026, 3, 12))
    with pytest.raises(NoShowTooEarlyError) as too_early:
        ensure_can_mark_no_show(CONFIRMED, CHECK_IN, date(2026, 3, 9))
    assert too_early.value.code == "no_show_too_early"


@pytest.mark.parametrize("status", [PENDING, IN_HOUSE, COMPLETED, CANCELLED, NO_SHOW])
def test_only_confirmed_can_be_marked_as_no_show(status):
    with pytest.raises(NoShowNotAllowedError) as refused:
        ensure_can_mark_no_show(status, CHECK_IN, date(2026, 3, 12))

    assert refused.value.code == "no_show_not_allowed"


def test_the_day_is_the_one_of_the_hotel_time_zone():
    assert hotel_local_date(LATE_NIGHT_BEFORE_IN_MEXICO, "America/Mexico_City") == date(2026, 3, 9)
    assert hotel_local_date(LATE_NIGHT_BEFORE_IN_MEXICO, "UTC") == date(2026, 3, 10)
    assert hotel_local_date(ARRIVAL_DAY_IN_AUCKLAND, "Pacific/Auckland") == date(2026, 3, 10)


# --- The detail offers No-show only from the check-in day ---


def reservation_room(check_in: date) -> ReservationRoomDetail:
    return ReservationRoomDetail(
        id=1,
        room_id=1,
        room_code="101",
        room_type_name="Doble",
        location_id=1,
        location_name="Sucursal",
        check_in_date=check_in,
        check_out_date=date(2026, 3, 13),
        guests_count=2,
        released_at=None,
        nights=(),
    )


async def actions_at(
    now: datetime, timezone: str, *check_ins: date
) -> tuple[ReservationAction, ...]:
    reservation = replace(
        detail(CONFIRMED), rooms=tuple(reservation_room(check_in) for check_in in check_ins)
    )
    use_case = GetReservation(
        OneReservationReader(reservation), policies_in(timezone), FakeClock(now)
    )
    return (await use_case.execute(1)).allowed_actions


async def test_no_show_is_not_offered_before_the_check_in_day_of_the_hotel():
    before = await actions_at(LATE_NIGHT_BEFORE_IN_MEXICO, "America/Mexico_City", CHECK_IN)
    on_the_day = await actions_at(ARRIVAL_DAY_AT_UTC_NOON, "America/Mexico_City", CHECK_IN)
    in_auckland = await actions_at(ARRIVAL_DAY_IN_AUCKLAND, "Pacific/Auckland", CHECK_IN)

    assert ReservationAction.MARK_NO_SHOW not in before
    assert ReservationAction.MARK_NO_SHOW in on_the_day
    assert ReservationAction.MARK_NO_SHOW in in_auckland
    assert ReservationAction.CANCEL in before


async def test_no_show_uses_the_earliest_arrival_of_the_rooms():
    actions = await actions_at(
        ARRIVAL_DAY_AT_UTC_NOON, "America/Mexico_City", date(2026, 3, 12), CHECK_IN
    )

    assert ReservationAction.MARK_NO_SHOW in actions


# --- Cancel ---


class Cancellation:
    def __init__(self, status: ReservationStatus, *, has_email: bool = True, paid: str = "1200.00"):
        self.repository = ClosingRepository()
        self.notifier = RecordingNotifier(has_email)
        self.audit = RecordingAuditLog()
        self.use_case = CancelReservation(
            LockedAccountPayments(account(status, paid)),
            self.repository,
            self.notifier,  # type: ignore[arg-type]
            self.audit,
            FakeClock(ARRIVAL_DAY_AT_UTC_NOON),
        )

    async def run(self, **changes: object):
        values: dict[str, Any] = {
            "user_id": 7,
            "reservation_id": 1,
            "reason": "  Cambio de planes  ",
            "confirmed": True,
        }
        return await self.use_case.execute(CancelReservationCommand(**(values | changes)))


@pytest.mark.parametrize("status", [PENDING, CONFIRMED])
async def test_cancelling_closes_as_guest_request_with_the_reason_and_the_guest_is_told(status):
    cancellation = Cancellation(status)

    result = await cancellation.run()

    assert cancellation.repository.closed == [
        (
            1,
            status,
            CANCELLED,
            CancellationType.GUEST_REQUEST,
            "Cambio de planes",
            7,
            ARRIVAL_DAY_AT_UTC_NOON,
        )
    ]
    assert cancellation.notifier.cancelled == [1]
    assert result.guest_notified is True
    assert result.released_room_ids == (4, 5)
    entry = cancellation.audit.entries[0]
    assert entry.action == "reservation_cancelled"


async def test_a_guest_without_email_is_reported_as_not_notified():
    cancellation = Cancellation(CONFIRMED, has_email=False)

    assert (await cancellation.run()).guest_notified is False
    assert len(cancellation.repository.closed) == 1


async def test_a_blank_reason_is_saved_as_none():
    cancellation = Cancellation(CONFIRMED)

    await cancellation.run(reason="   ")

    assert cancellation.repository.closed[0][4] is None


async def test_cancelling_needs_the_confirmation_and_a_reason_that_fits():
    cancellation = Cancellation(CONFIRMED)

    with pytest.raises(FieldValidationError) as unconfirmed:
        await cancellation.run(confirmed=False)
    with pytest.raises(FieldValidationError) as too_long:
        await cancellation.run(reason="x" * 256)

    assert unconfirmed.value.field == "confirmed"
    assert too_long.value.field == "reason"
    assert cancellation.repository.closed == []


@pytest.mark.parametrize("status", [IN_HOUSE, COMPLETED, CANCELLED, NO_SHOW])
async def test_a_reservation_in_another_status_is_not_cancelled_nor_notified(status):
    cancellation = Cancellation(status)

    with pytest.raises(ReservationNotCancellableError):
        await cancellation.run()

    assert cancellation.repository.closed == []
    assert cancellation.notifier.cancelled == []
    assert cancellation.audit.entries == []


# --- No-show ---


class NoShow:
    def __init__(self, status: ReservationStatus, now: datetime, timezone: str):
        self.repository = ClosingRepository()
        self.audit = RecordingAuditLog()
        self.use_case = MarkReservationNoShow(
            LockedAccountPayments(account(status)),
            self.repository,
            policies_in(timezone),
            self.audit,
            FakeClock(now),
        )

    async def run(self, confirmed: bool = True) -> tuple[int, ...]:
        return await self.use_case.execute(MarkNoShowCommand(7, 1, confirmed))


async def test_no_show_closes_the_reservation_without_cancellation_type():
    no_show = NoShow(CONFIRMED, ARRIVAL_DAY_AT_UTC_NOON, "America/Mexico_City")

    assert await no_show.run() == (4, 5)

    assert no_show.repository.closed == [
        (1, CONFIRMED, NO_SHOW, None, NO_SHOW_REASON, 7, ARRIVAL_DAY_AT_UTC_NOON)
    ]
    assert no_show.audit.entries[0].action == "reservation_marked_no_show"


async def test_no_show_is_refused_before_the_check_in_day_in_the_hotel_time_zone():
    # It is already March 10 in UTC, but still March 9 in Mexico City.
    early = NoShow(CONFIRMED, LATE_NIGHT_BEFORE_IN_MEXICO, "America/Mexico_City")
    utc_hotel = NoShow(CONFIRMED, LATE_NIGHT_BEFORE_IN_MEXICO, "UTC")

    with pytest.raises(NoShowTooEarlyError):
        await early.run()
    await utc_hotel.run()

    assert early.repository.closed == []
    assert len(utc_hotel.repository.closed) == 1


async def test_no_show_needs_the_confirmation_and_a_confirmed_reservation():
    with pytest.raises(FieldValidationError):
        await NoShow(CONFIRMED, ARRIVAL_DAY_AT_UTC_NOON, "UTC").run(confirmed=False)
    with pytest.raises(NoShowNotAllowedError):
        await NoShow(PENDING, ARRIVAL_DAY_AT_UTC_NOON, "UTC").run()
