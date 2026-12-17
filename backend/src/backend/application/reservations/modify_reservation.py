from collections.abc import Sequence
from dataclasses import dataclass

from backend.application.emails import GuestNotifier
from backend.application.reservations.reservation_plan import RoomRequest
from backend.application.reservations.stay_changer import (
    AppliedStayChange,
    StayChangeQuote,
    StayChanger,
)
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.availability import StayRange
from backend.domain.ports import AuditLog
from backend.domain.reservations import StayPlacement, describe_stay_change


@dataclass(frozen=True, slots=True)
class ModifyReservationCommand:
    user_id: int
    reservation_id: int
    stay: StayRange
    rooms: Sequence[RoomRequest]
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class ModifiedReservation:
    change: AppliedStayChange
    guest_notified: bool  # False when the guest has no email: the screen says so


class QuoteStayChange:
    """The comparison of a change of stay (`cotizar-cambio`): previous total, new total, difference and new deposit.

    Also tells 409 `room_not_available` and 409 `reservation_not_modifiable`. Nothing is written.
    """

    def __init__(self, changer: StayChanger) -> None:
        self._changer = changer

    async def execute(
        self, reservation_id: int, stay: StayRange, rooms: Sequence[RoomRequest]
    ) -> StayChangeQuote:
        return await self._changer.quote(reservation_id, stay, rooms)


class ModifyReservation:
    """Changes the stay of a reservation, tells the guest and leaves it in the audit log (HU-15, RF-20).

    `StayChanger` does the change and its validations; here, in the same transaction, the email
    `reservation_changed` is queued when the guest has one (the notifier reads the reservation
    already changed) and `reservation_modified` records the stay and the amounts before and after.
    Any error rolls everything back, email included.
    """

    def __init__(self, changer: StayChanger, notifier: GuestNotifier, audit_log: AuditLog) -> None:
        self._changer = changer
        self._notifier = notifier
        self._audit_log = audit_log

    async def execute(self, command: ModifyReservationCommand) -> ModifiedReservation:
        change = await self._changer.apply(
            command.reservation_id, command.stay, command.rooms, command.user_id
        )
        quote = change.quote
        comparison = quote.comparison
        notified = await self._notifier.notify_changed(
            command.reservation_id,
            describe_stay_change(quote.previous, quote.new, comparison.new_total),
        )
        if change.confirmed_by_change:
            # HU-29: the confirmation goes out as soon as the reservation is confirmed.
            await self._notifier.notify_confirmed(command.reservation_id)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_modified",
                entity_type="reservation",
                entity_id=command.reservation_id,
                old_values={
                    "rooms": _described(quote.previous),
                    "total": comparison.previous_total,
                    "deposit_required": comparison.previous_deposit_required,
                },
                new_values={
                    "rooms": _described(quote.new),
                    "total": comparison.new_total,
                    "deposit_required": comparison.new_deposit_required,
                    "paid_total": comparison.paid_total,
                    "status": change.status,
                    "guest_notified": notified,
                },
                ip_address=command.ip_address,
            )
        )
        return ModifiedReservation(change, notified)


def _described(placements: Sequence[StayPlacement]) -> list[dict[str, object]]:
    return [
        {
            "room": placement.room_code,
            "check_in": placement.check_in.isoformat(),
            "check_out": placement.check_out.isoformat(),
            "guests": placement.guests,
        }
        for placement in placements
    ]
