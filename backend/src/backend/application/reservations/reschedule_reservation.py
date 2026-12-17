from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from backend.application.emails import GuestNotifier
from backend.application.reservations.modify_reservation import ModifiedReservation
from backend.application.reservations.reservation_plan import RoomRequest
from backend.application.reservations.stay_changer import StayChangeQuote, StayChanger
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.availability import StayRange
from backend.domain.ports import AuditLog, Clock, HotelPoliciesRepository, ReservationReader
from backend.domain.reservations import (
    ReschedulingWindow,
    ReservationDetail,
    StayPlacement,
    ensure_can_reschedule,
    rescheduling_window,
)


@dataclass(frozen=True, slots=True)
class RescheduleReservationCommand:
    user_id: int
    reservation_id: int
    stay: StayRange
    rooms: Sequence[RoomRequest]
    ip_address: str | None = None


class ReschedulingWindows:
    """The dates a reservation may be rescheduled to (see `domain/reservations/rescheduling.py`)."""

    def __init__(self, policies: HotelPoliciesRepository, clock: Clock) -> None:
        self._policies = policies
        self._clock = clock

    async def of(self, detail: ReservationDetail) -> ReschedulingWindow:
        """Raises ReservationNotReschedulableError (409) unless the reservation is «Confirmada»."""
        ensure_can_reschedule(detail.status)
        assert detail.confirmed_at is not None  # a confirmed reservation always has its date
        values = require_found("policies", await self._policies.get()).values
        return rescheduling_window(
            detail.confirmed_at,
            values.reschedule_validity_value,
            values.reschedule_validity_unit,
            values.timezone,
            self._clock.now(),
        )


class ReschedulingRule:
    """HU-17: the `StayChangeRule` of a rescheduling: only «Confirmada», only inside the validity (422 `outside_validity`)."""

    def __init__(self, windows: ReschedulingWindows) -> None:
        self._windows = windows

    async def ensure_allowed(self, detail: ReservationDetail, stay: StayRange) -> None:
        (await self._windows.of(detail)).ensure_allows(stay)


class GetReschedulingWindow:
    """The deadline and the dates the screen may offer (`GET /reservaciones/{id}/vigencia`)."""

    def __init__(self, reader: ReservationReader, windows: ReschedulingWindows) -> None:
        self._reader = reader
        self._windows = windows

    async def execute(self, reservation_id: int) -> ReschedulingWindow:
        detail = require_found("reservation", await self._reader.get_detail(reservation_id))
        return await self._windows.of(detail)


class QuoteReschedule:
    """The comparison of a rescheduling, with the same rules as the real one. Nothing is written."""

    def __init__(self, changer: StayChanger) -> None:
        self._changer = changer

    async def execute(
        self, reservation_id: int, stay: StayRange, rooms: Sequence[RoomRequest]
    ) -> StayChangeQuote:
        return await self._changer.quote(reservation_id, stay, rooms)


class RescheduleReservation:
    """Moves a «Confirmada» reservation to other dates keeping its guest and its deposit (HU-17, RF-22).

    `StayChanger` (HU-15, with `ReschedulingRule`) does it: the nights are priced again with the
    rates of the new dates, the payments stay, and a new total below what was paid is refused (422
    `total_below_paid`, nothing is refunded). Rooms may change too: any free room of the new dates.
    In the same transaction `reservation_rescheduled` is queued when the guest has an email (it reads
    the reservation already moved and carries the previous dates) and the audit log keeps both stays.
    """

    def __init__(self, changer: StayChanger, notifier: GuestNotifier, audit_log: AuditLog) -> None:
        self._changer = changer
        self._notifier = notifier
        self._audit_log = audit_log

    async def execute(self, command: RescheduleReservationCommand) -> ModifiedReservation:
        change = await self._changer.apply(
            command.reservation_id, command.stay, command.rooms, command.user_id
        )
        quote = change.quote
        comparison = quote.comparison
        previous_check_in, previous_check_out = _span(quote.previous)
        notified = await self._notifier.notify_rescheduled(
            command.reservation_id, previous_check_in, previous_check_out
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_rescheduled",
                entity_type="reservation",
                entity_id=command.reservation_id,
                old_values={
                    "check_in": previous_check_in.isoformat(),
                    "check_out": previous_check_out.isoformat(),
                    "rooms": _room_codes(quote.previous),
                    "total": comparison.previous_total,
                    "deposit_required": comparison.previous_deposit_required,
                },
                new_values={
                    "check_in": quote.plan.stay.check_in.isoformat(),
                    "check_out": quote.plan.stay.check_out.isoformat(),
                    "rooms": _room_codes(quote.new),
                    "total": comparison.new_total,
                    "deposit_required": comparison.new_deposit_required,
                    "paid_total": comparison.paid_total,
                    "guest_notified": notified,
                },
                ip_address=command.ip_address,
            )
        )
        return ModifiedReservation(change, notified)


def _span(placements: Sequence[StayPlacement]) -> tuple[date, date]:
    return min(p.check_in for p in placements), max(p.check_out for p in placements)


def _room_codes(placements: Sequence[StayPlacement]) -> list[str]:
    return sorted(p.room_code for p in placements)
