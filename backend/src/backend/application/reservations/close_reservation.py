from dataclasses import dataclass

from backend.application.emails import GuestNotifier
from backend.application.reservations.get_reservation import DEFAULT_TIMEZONE
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import CancellationType, ReservationStatus
from backend.domain.errors import FieldValidationError
from backend.domain.ports import (
    AuditLog,
    Clock,
    HotelPoliciesRepository,
    PaymentRepository,
    ReservationRepository,
)
from backend.domain.reservations import (
    CANCELLATION_CONFIRMATION_MESSAGE,
    MAX_CLOSING_REASON_LENGTH,
    NO_SHOW_CONFIRMATION_MESSAGE,
    NO_SHOW_REASON,
    REASON_TOO_LONG_MESSAGE,
    ensure_can_cancel,
    ensure_can_mark_no_show,
    hotel_local_date,
)


@dataclass(frozen=True, slots=True)
class CancelReservationCommand:
    user_id: int
    reservation_id: int
    reason: str | None
    confirmed: bool
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class MarkNoShowCommand:
    user_id: int
    reservation_id: int
    confirmed: bool
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class CancelledReservation:
    released_room_ids: tuple[int, ...]
    guest_notified: bool  # False when the guest has no email: the screen says so


class CancelReservation:
    """Cancels a reservation at the guest's request, frees its rooms and tells the guest (HU-16, RF-21).

    In the transaction of the request, in this order:
    1. the explicit confirmation (`confirmed`) and the optional reason are validated (422);
    2. the reservation is locked (`FOR UPDATE`, the lock a payment or a change takes), so a payment
       that is being charged finishes first and a later one finds it cancelled;
    3. only «Pendiente de anticipo» and «Confirmada» can be cancelled (409 `reservation_not_cancellable`);
    4. `reservation_cancelled` is queued when the guest has an email. It goes BEFORE releasing the
       rooms because the notifier takes its snapshot (dates, rooms, amounts) from the active rooms;
    5. rooms are released and the reservation becomes `cancelled` as `guest_request`, with the reason in
       the history (`ReservationRepository.close_reservation`, shared with the expiration of holds);
    6. the audit log records `reservation_cancelled`.
    The deposit is not refunded nor deleted: the payments stay.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        reservations: ReservationRepository,
        notifier: GuestNotifier,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._payments = payments
        self._reservations = reservations
        self._notifier = notifier
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: CancelReservationCommand) -> CancelledReservation:
        if not command.confirmed:
            raise FieldValidationError("confirmed", CANCELLATION_CONFIRMATION_MESSAGE)
        reason = _optional_reason(command.reason)
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        ensure_can_cancel(account.status)

        notified = await self._notifier.notify_cancelled(command.reservation_id)
        released_room_ids = await self._reservations.close_reservation(
            command.reservation_id,
            account.status,
            ReservationStatus.CANCELLED,
            CancellationType.GUEST_REQUEST,
            reason,
            command.user_id,
            self._clock.now(),
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_cancelled",
                entity_type="reservation",
                entity_id=command.reservation_id,
                old_values={"status": account.status},
                new_values={
                    "status": ReservationStatus.CANCELLED,
                    "cancellation_type": CancellationType.GUEST_REQUEST,
                    "reason": reason,
                    "paid_total": account.paid_total,
                    "released_room_ids": list(released_room_ids),
                    "guest_notified": notified,
                },
                ip_address=command.ip_address,
            )
        )
        return CancelledReservation(released_room_ids, notified)


class MarkReservationNoShow:
    """Marks as No-show a «Confirmada» reservation whose guest did not arrive, and frees its rooms (HU-16, RF-23).

    Same order as the cancellation: confirmation (422), lock of the reservation, then the rules (409):
    `no_show_not_allowed` if it is not «Confirmada» and `no_show_too_early` before the check-in day, which
    is the earliest arrival of its rooms on the calendar of the hotel's time zone (the policy). No email
    goes to the guest. The deposit is kept. The audit log records `reservation_marked_no_show`.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        reservations: ReservationRepository,
        policies: HotelPoliciesRepository,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._payments = payments
        self._reservations = reservations
        self._policies = policies
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: MarkNoShowCommand) -> tuple[int, ...]:
        if not command.confirmed:
            raise FieldValidationError("confirmed", NO_SHOW_CONFIRMATION_MESSAGE)
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        now = self._clock.now()
        policies = await self._policies.get()
        today = hotel_local_date(now, policies.values.timezone if policies else DEFAULT_TIMEZONE)
        ensure_can_mark_no_show(account.status, account.check_in_date, today)

        released_room_ids = await self._reservations.close_reservation(
            command.reservation_id,
            account.status,
            ReservationStatus.NO_SHOW,
            None,
            NO_SHOW_REASON,
            command.user_id,
            now,
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_marked_no_show",
                entity_type="reservation",
                entity_id=command.reservation_id,
                old_values={"status": account.status},
                new_values={
                    "status": ReservationStatus.NO_SHOW,
                    "paid_total": account.paid_total,
                    "released_room_ids": list(released_room_ids),
                },
                ip_address=command.ip_address,
            )
        )
        return released_room_ids


def _optional_reason(reason: str | None) -> str | None:
    cleaned = (reason or "").strip()
    if len(cleaned) > MAX_CLOSING_REASON_LENGTH:
        raise FieldValidationError("reason", REASON_TOO_LONG_MESSAGE)
    return cleaned or None
