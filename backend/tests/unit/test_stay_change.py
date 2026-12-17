"""HU-15: the comparison, the rules and the StayChanger, without a database."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from backend.application.reservations import RoomRequest, StayChanger
from backend.domain.availability import RoomBooking, StayRange
from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError, RoomNotAvailableError
from backend.domain.payments import NewPayment, Receipt, ReservationAccount
from backend.domain.ports import PaymentRepository, ReservationReader
from backend.domain.reservations import (
    NewReservationRoom,
    ReservationAccountSummary,
    ReservationDetail,
    ReservationNightDetail,
    ReservationNotModifiableError,
    ReservationRoomDetail,
    StayChangeComparison,
    StayPlacement,
    TotalBelowPaidError,
    describe_stay_change,
    ensure_stay_can_change,
)
from tests.unit.test_reservations_use_cases import NOW, STAY, Hotel, InMemoryReservationRepository

PENDING = ReservationStatus.PENDING_DEPOSIT
CONFIRMED = ReservationStatus.CONFIRMED


def money(value: str) -> Decimal:
    return Decimal(value)


def comparison(**changes: object) -> StayChangeComparison:
    return replace(
        StayChangeComparison(
            previous_total=money("2400.00"),
            new_total=money("3200.00"),
            previous_deposit_required=money("1200.00"),
            new_deposit_required=money("1600.00"),
            paid_total=money("1200.00"),
        ),
        **changes,  # type: ignore[arg-type]
    )


# --- Pure rules ---


def test_the_comparison_gives_the_difference_and_what_is_missing_of_the_new_deposit():
    result = comparison()

    assert result.difference == money("800.00")
    assert result.deposit_shortfall == money("400.00")
    assert not result.deposit_is_covered


def test_a_lower_total_has_a_negative_difference_and_no_shortfall():
    result = comparison(new_total=money("1600.00"), new_deposit_required=money("800.00"))

    assert result.difference == money("-800.00")
    assert result.deposit_shortfall == money("0.00")
    assert result.deposit_is_covered


def test_a_total_below_what_is_paid_is_refused_but_the_same_amount_is_allowed():
    comparison(new_total=money("1200.00")).ensure_not_below_paid()

    with pytest.raises(TotalBelowPaidError) as error:
        comparison(new_total=money("1199.99")).ensure_not_below_paid()

    assert error.value.paid_total == money("1200.00")
    assert "reembolsos" in error.value.message


@pytest.mark.parametrize(
    ("status", "allowed"),
    [(PENDING, True), (CONFIRMED, True)]
    + [(status, False) for status in ReservationStatus if status not in (PENDING, CONFIRMED)],
)
def test_only_pending_and_confirmed_reservations_can_change_their_stay(
    status: ReservationStatus, allowed: bool
):
    if allowed:
        ensure_stay_can_change(status)
        return
    with pytest.raises(ReservationNotModifiableError) as error:
        ensure_stay_can_change(status)
    assert isinstance(error.value, ConflictError)
    assert error.value.code == "reservation_not_modifiable"


def placement(code: str, check_in: int, check_out: int, guests: int = 2) -> StayPlacement:
    return StayPlacement(code, date(2026, 3, check_in), date(2026, 3, check_out), guests)


def test_the_summary_for_the_guest_names_only_what_changed():
    before = [placement("101", 10, 13)]
    total = money("3200.00")

    assert describe_stay_change(before, [placement("101", 10, 14)], total) == (
        "Fechas: del 10 de marzo de 2026 al 14 de marzo de 2026; Nuevo total: $3,200.00."
    )
    assert describe_stay_change(before, [placement("102", 10, 13)], total) == (
        "Habitaciones: 102; Nuevo total: $3,200.00."
    )
    assert describe_stay_change(before, [placement("101", 10, 13, guests=3)], total) == (
        "Personas: 3; Nuevo total: $3,200.00."
    )
    assert describe_stay_change(before, before, total) == (
        "Se actualizaron los datos de tu estancia."
    )


# --- StayChanger ---


def room_detail(room_id: int, code: str, stay: StayRange = STAY) -> ReservationRoomDetail:
    return ReservationRoomDetail(
        id=room_id,
        room_id=room_id,
        room_code=code,
        room_type_name="Doble",
        location_id=1,
        location_name="Centro",
        check_in_date=stay.check_in,
        check_out_date=stay.check_out,
        guests_count=2,
        released_at=None,
        nights=tuple(
            ReservationNightDetail(
                night=day,
                room_rate=money("800.00"),
                extra_persons=0,
                extra_person_rate=money("0.00"),
            )
            for day in stay.days()
        ),
    )


def detail(status: ReservationStatus = CONFIRMED, paid: str = "0.00") -> ReservationDetail:
    zero = money("0.00")
    return ReservationDetail(
        id=1,
        folio="R-000001",
        status=status,
        source=None,
        guest_id=1,
        guest_name="Lucía",
        guest_phone="555",
        guest_email=None,
        deposit_percentage=money("40.00"),
        hold_expires_at=None,
        confirmed_at=None,
        actual_check_in_at=None,
        actual_check_out_at=None,
        cancellation_type=None,
        cancelled_at=None,
        notes=None,
        created_at=NOW,
        account=ReservationAccountSummary(
            lodging_total=money("2400.00"),
            charges_total=zero,
            deposit_required=money("960.00"),
            deposit_paid=zero,
            paid_total=money(paid),
            balance_due=money("2400.00") - money(paid),
        ),
        rooms=(room_detail(1, "101"),),
    )


class Reader(ReservationReader):
    def __init__(self, reservation: ReservationDetail) -> None:
        self.reservation = reservation

    async def search(self, filters, page_request):  # type: ignore[no-untyped-def]
        raise NotImplementedError

    async def get_detail(self, reservation_id: int) -> ReservationDetail | None:
        return self.reservation

    async def list_status_history(self, reservation_id: int):  # type: ignore[no-untyped-def]
        raise NotImplementedError


class LockingPayments(PaymentRepository):
    def __init__(self, events: list[str], reservation: ReservationDetail) -> None:
        self._events = events
        self._reservation = reservation

    async def lock_reservation_account(self, reservation_id: int) -> ReservationAccount | None:
        self._events.append("lock reservation")
        account = self._reservation.account
        return ReservationAccount(
            reservation_id=1,
            folio="R-000001",
            status=self._reservation.status,
            guest_id=1,
            check_in_date=STAY.check_in,
            check_out_date=STAY.check_out,
            deposit_required=account.deposit_required,
            paid_total=account.paid_total,
            balance_due=account.balance_due,
        )

    async def add(self, new_payment: NewPayment) -> int:
        raise NotImplementedError

    async def get_receipt(self, payment_id: int) -> Receipt | None:
        raise NotImplementedError

    async def mark_printed(self, payment_id: int, printed_at: datetime) -> None:
        raise NotImplementedError


class RecordingReservations(InMemoryReservationRepository):
    def __init__(self, events: list[str], bookings) -> None:  # type: ignore[no-untyped-def]
        super().__init__(bookings)
        self._events = events
        self.replaced: list[tuple[int, tuple[NewReservationRoom, ...]]] = []
        self.confirmed: list[int] = []

    async def replace_stay(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        self._events.append("replace")
        self.replaced.append((reservation_id, tuple(rooms)))

    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        self.confirmed.append(reservation_id)


class Change:
    def __init__(self, status: ReservationStatus = CONFIRMED, paid: str = "0.00") -> None:
        self.hotel = Hotel()
        self.events: list[str] = []
        reservation = detail(status, paid)
        self.reservations = RecordingReservations(self.events, self.hotel.bookings)
        self.changer = StayChanger(
            self.hotel.planner,
            LockingPayments(self.events, reservation),
            Reader(reservation),
            self.hotel.bookings,
            self.reservations,
            self.hotel.clock,
        )
        # The reservation holds room 1 for its current stay.
        self.hotel.bookings.bookings.append(
            RoomBooking(1, 1, "R-000001", status, "Lucía", STAY.check_in, STAY.check_out)
        )

    async def apply(self, stay: StayRange, *rooms: RoomRequest):  # type: ignore[no-untyped-def]
        return await self.changer.apply(1, stay, rooms, user_id=7)


async def test_the_quote_compares_with_the_percentage_copied_in_the_reservation():
    change = Change()

    quote = await change.changer.quote(1, STAY, [RoomRequest(1, 2), RoomRequest(2, 2)])

    comparison = quote.comparison
    assert (comparison.previous_total, comparison.new_total) == (money("2400.00"), money("4800.00"))
    # 40 % of the reservation, not the 50 % of today's policy.
    assert comparison.new_deposit_required == money("1920.00")
    assert quote.plan.deposit_percentage == money("40.00")
    assert [placement.room_code for placement in quote.previous] == ["101"]


async def test_the_own_room_does_not_block_a_stay_that_overlaps_the_old_one():
    change = Change()
    shifted = StayRange(date(2026, 3, 11), date(2026, 3, 14))

    quote = await change.changer.quote(1, shifted, [RoomRequest(1, 2)])

    assert quote.comparison.new_total == money("2400.00")


async def test_another_reservation_still_blocks_the_room():
    change = Change()
    change.hotel.book(room_id=2)

    with pytest.raises(RoomNotAvailableError) as error:
        await change.changer.quote(1, STAY, [RoomRequest(2, 2)])

    assert error.value.room_ids == (2,)


async def test_applying_locks_the_reservation_then_the_new_and_current_rooms_in_id_order():
    change = Change()

    await change.apply(STAY, RoomRequest(3 - 1, 2))  # moves from room 1 to room 2

    assert change.hotel.bookings.locked == [[1, 2]]
    assert change.events == ["lock reservation", "replace"]
    assert change.reservations.replaced[0][0] == 1


async def test_a_refused_change_replaces_nothing():
    change = Change(paid="2400.00")

    with pytest.raises(TotalBelowPaidError):
        await change.apply(StayRange(STAY.check_in, date(2026, 3, 11)), RoomRequest(1, 2))
    with pytest.raises(RoomNotAvailableError):
        change.hotel.book(room_id=2)
        await change.apply(STAY, RoomRequest(2, 2))

    assert change.reservations.replaced == []


async def test_a_pending_reservation_with_the_new_deposit_covered_is_confirmed():
    covered = Change(PENDING, paid="500.00")
    short = Change(PENDING, paid="100.00")
    confirmed = Change(CONFIRMED, paid="100.00")
    nothing_paid = Change(PENDING)
    one_night = StayRange(STAY.check_in, date(2026, 3, 11))  # 800, deposit 40 % = 320

    results = [
        await change.apply(one_night, RoomRequest(1, 2))
        for change in (covered, short, confirmed, nothing_paid)
    ]

    assert [result.status for result in results] == [CONFIRMED, PENDING, CONFIRMED, PENDING]
    assert covered.reservations.confirmed == [1]
    assert short.reservations.confirmed == nothing_paid.reservations.confirmed == []
    assert confirmed.reservations.confirmed == []  # it already was
