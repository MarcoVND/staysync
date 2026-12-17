from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from backend.application.reservations.reservation_plan import (
    ReservationPlan,
    ReservationPlanner,
    RoomRequest,
)
from backend.application.shared.require_found import require_found
from backend.domain.availability import StayRange
from backend.domain.enums import ReservationStatus
from backend.domain.ports import (
    Clock,
    PaymentRepository,
    ReservationReader,
    ReservationRepository,
    RoomBookingRepository,
)
from backend.domain.reservations import (
    ReservationDetail,
    ReservationRoomDetail,
    StayChangeComparison,
    StayPlacement,
    deposit_required,
    ensure_stay_can_change,
)


class StayChangeRule(Protocol):
    """What a kind of change demands before the stay is priced: the status and any limit on the new dates."""

    async def ensure_allowed(self, detail: ReservationDetail, stay: StayRange) -> None: ...


class ModificationRule:
    """HU-15: any reservation «Pendiente de anticipo» or «Confirmada» may change dates, rooms and people."""

    async def ensure_allowed(self, detail: ReservationDetail, stay: StayRange) -> None:
        ensure_stay_can_change(detail.status)


@dataclass(frozen=True, slots=True)
class StayChangeQuote:
    """The new stay priced with today's rates, next to the stay it replaces."""

    plan: ReservationPlan
    comparison: StayChangeComparison
    previous: tuple[StayPlacement, ...]

    @property
    def new(self) -> tuple[StayPlacement, ...]:
        return tuple(
            StayPlacement(
                planned.room.code, self.plan.stay.check_in, self.plan.stay.check_out, planned.guests
            )
            for planned in self.plan.rooms
        )


@dataclass(frozen=True, slots=True)
class AppliedStayChange:
    quote: StayChangeQuote
    status: ReservationStatus  # `confirmed` if the new deposit is covered by what was paid
    confirmed_by_change: bool = False  # it was pending and the change confirmed it


class StayChanger:
    """Changes the dates, rooms or people of a reservation that has not started (HU-15, RF-20; HU-17 reuses it).

    It never touches the guest, the folio, the payments, the deposit percentage or the history:
    it only swaps the stay. Both operations ask the `StayChangeRule` (HU-15: the `modify` action of the
    status; HU-17: only «Confirmada» and inside the validity of the deposit), keep the
    percentage of deposit copied into the reservation, and refuse (422 `total_below_paid`) a new
    total below what is already paid, because nothing is refunded.

    - `quote` writes nothing: it prices the new stay with the current rates and checks the rooms.
    - `apply` repeats everything inside the transaction of the request, in this order:
      lock the reservation (the lock a payment takes, so the paid amount cannot move), lock the new
      and the current rooms together (`FOR UPDATE`, in id order, so concurrent changes and creations
      of the same rooms wait one after the other), read the bookings again ignoring this very
      reservation, and replace the rooms and frozen nights (`ReservationRepository.replace_stay`).
      The exclusion constraint of the database is the last defense (409 `room_not_available`).
    A reservation waiting for its deposit becomes `confirmed` when the new total leaves what it
    paid covering the deposit: otherwise the scheduled task could cancel a reservation already paid.
    A confirmed one stays confirmed even if the new deposit is higher than what it paid: the
    comparison shows the shortfall (`deposit_shortfall`).
    """

    def __init__(
        self,
        planner: ReservationPlanner,
        payments: PaymentRepository,
        reader: ReservationReader,
        bookings: RoomBookingRepository,
        reservations: ReservationRepository,
        clock: Clock,
        rule: StayChangeRule | None = None,
    ) -> None:
        self._rule = rule or ModificationRule()
        self._planner = planner
        self._payments = payments
        self._reader = reader
        self._bookings = bookings
        self._reservations = reservations
        self._clock = clock

    async def quote(
        self, reservation_id: int, stay: StayRange, requests: Sequence[RoomRequest]
    ) -> StayChangeQuote:
        detail = require_found("reservation", await self._reader.get_detail(reservation_id))
        await self._rule.ensure_allowed(detail, stay)
        quote = await self._price(detail, stay, requests)
        await self._planner.ensure_rooms_are_free(quote.plan, reservation_id)
        quote.comparison.ensure_not_below_paid()
        return quote

    async def apply(
        self, reservation_id: int, stay: StayRange, requests: Sequence[RoomRequest], user_id: int
    ) -> AppliedStayChange:
        require_found("reservation", await self._payments.lock_reservation_account(reservation_id))
        # Read after the lock: what a payment committed a moment ago is already in the account.
        detail = require_found("reservation", await self._reader.get_detail(reservation_id))
        await self._rule.ensure_allowed(detail, stay)
        quote = await self._price(detail, stay, requests)

        await self._bookings.lock_rooms(
            sorted({*quote.plan.room_ids, *(room.room_id for room in _current_rooms(detail))})
        )
        await self._planner.ensure_rooms_are_free(quote.plan, reservation_id)
        quote.comparison.ensure_not_below_paid()

        await self._reservations.replace_stay(reservation_id, quote.plan.to_new_rooms())
        status = detail.status
        confirmed_by_change = self._now_covers_the_deposit(detail, quote)
        if confirmed_by_change:
            await self._reservations.confirm(reservation_id, self._clock.now(), user_id)
            status = ReservationStatus.CONFIRMED
        return AppliedStayChange(quote, status, confirmed_by_change)

    async def _price(
        self, detail: ReservationDetail, stay: StayRange, requests: Sequence[RoomRequest]
    ) -> StayChangeQuote:
        # The percentage copied into the reservation stays; the hold of the plan is not used here.
        plan = replace(
            await self._planner.plan(stay, requests), deposit_percentage=detail.deposit_percentage
        )
        account = detail.account
        return StayChangeQuote(
            plan=plan,
            comparison=StayChangeComparison(
                previous_total=account.lodging_total,
                new_total=plan.total,
                previous_deposit_required=account.deposit_required,
                new_deposit_required=deposit_required(plan.total, detail.deposit_percentage),
                paid_total=account.paid_total,
            ),
            previous=tuple(
                StayPlacement(
                    room.room_code, room.check_in_date, room.check_out_date, room.guests_count
                )
                for room in _current_rooms(detail)
            ),
        )

    @staticmethod
    def _now_covers_the_deposit(detail: ReservationDetail, quote: StayChangeQuote) -> bool:
        comparison = quote.comparison
        return (
            detail.status is ReservationStatus.PENDING_DEPOSIT
            and comparison.paid_total > 0
            and comparison.deposit_is_covered
        )


def _current_rooms(detail: ReservationDetail) -> tuple[ReservationRoomDetail, ...]:
    return tuple(room for room in detail.rooms if room.released_at is None)
