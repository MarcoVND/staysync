from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal

from backend.application.cleaning.notify_dirty_rooms import DirtyRoomNotifier
from backend.application.reservations.get_reservation import DEFAULT_TIMEZONE
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import CleaningTaskStatus, ReservationStatus, RoomStatus
from backend.domain.extra_charges import LATE_CHECKOUT_SYSTEM_CODE
from backend.domain.ports import (
    AuditLog,
    CheckOutRepository,
    Clock,
    ExtraChargeRepository,
    HotelPoliciesRepository,
    PaymentRepository,
    ReservationChargeRepository,
    ReservationReader,
)
from backend.domain.realtime import RealtimeEvent
from backend.domain.reservations import (
    CheckOutRecord,
    LateCheckoutSuggestion,
    ReservationCharge,
    ReservationDetail,
    ensure_can_check_out,
    late_checkout_suggestion,
)

DEFAULT_CHECK_OUT_TIME = time(12, 0)


@dataclass(frozen=True, slots=True)
class AccountStatement:
    """The full account of a stay: lodging per night and room, charges, payments and totals."""

    detail: ReservationDetail
    charges: tuple[ReservationCharge, ...]
    late_checkout_suggestion: LateCheckoutSuggestion | None
    hotel_timezone: str


@dataclass(frozen=True, slots=True)
class CheckOutCommand:
    hotel_id: int
    user_id: int
    reservation_id: int
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class CheckedOut:
    reservation_id: int
    dirty_room_ids: tuple[int, ...]
    new_task_room_ids: tuple[int, ...]
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class GetAccountStatement:
    """The account statement of a reservation (HU-20): what the check-out screen shows. 404 if it does not exist.

    It suggests the late check-out charge of the catalog when the stay is «En estancia», it is past the
    hotel's check-out time of the departure day (the last room to leave, on the hotel's time zone) or past the
    departure day, the charge is active and the account does not carry it yet. Nothing is added.
    """

    def __init__(
        self,
        reader: ReservationReader,
        charges: ReservationChargeRepository,
        catalog: ExtraChargeRepository,
        policies: HotelPoliciesRepository,
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._charges = charges
        self._catalog = catalog
        self._policies = policies
        self._clock = clock

    async def execute(self, reservation_id: int) -> AccountStatement:
        detail = require_found("reservation", await self._reader.get_detail(reservation_id))
        charges = await self._charges.list_for_reservation(reservation_id)
        current = await self._policies.get()
        timezone = current.values.timezone if current else DEFAULT_TIMEZONE
        check_out_time = current.values.check_out_time if current else DEFAULT_CHECK_OUT_TIME
        departure = _departure_date(detail)
        suggestion = None
        if departure is not None:
            suggestion = late_checkout_suggestion(
                status=detail.status,
                charge_type=await self._catalog.get_by_system_code(LATE_CHECKOUT_SYSTEM_CODE),
                charged_type_ids={charge.extra_charge_type_id for charge in charges},
                now=self._clock.now(),
                check_out_date=departure,
                check_out_time=check_out_time,
                timezone_name=timezone,
            )
        return AccountStatement(detail, tuple(charges), suggestion, timezone)


class CheckOutReservation:
    """Closes the stay of a guest «En estancia» with the account settled (HU-20).

    In the transaction of the request, in this order:
    1. the reservation is locked (`FOR UPDATE`, like a payment or a charge), so a payment in progress finishes first;
    2. only «En estancia» (409 `check_out_not_allowed`) and with a balance of $0 (409 `balance_due`);
    3. the reservation becomes «Finalizada» with `actual_check_out_at` now, its active rooms «Sucia», every
       room gets an open cleaning task (the open one is reused) and the history entry is added;
    4. the housekeeping staff of the location gets «Habitación sucia» for each NEW task (HU-26);
    5. the audit log records `reservation_checked_out`.
    The events are returned and the API publishes them in the same transaction (delivered on commit):
    `reservation.changed`, `room.status_changed` per room, `cleaning_task.changed` per new task and
    `notification.created` per notice.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        check_outs: CheckOutRepository,
        dirty_room_notifier: DirtyRoomNotifier,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._payments = payments
        self._check_outs = check_outs
        self._dirty_room_notifier = dirty_room_notifier
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: CheckOutCommand) -> CheckedOut:
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        ensure_can_check_out(account.status, account.balance_due)
        now = self._clock.now()
        result = await self._check_outs.check_out(
            CheckOutRecord(
                reservation_id=account.reservation_id,
                checked_out_at=now,
                changed_by=command.user_id,
                changed_at=now,
            )
        )
        notified = await self._dirty_room_notifier.notify(result.new_tasks)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_checked_out",
                entity_type="reservation",
                entity_id=account.reservation_id,
                old_values={"status": ReservationStatus.IN_HOUSE},
                new_values={
                    "status": ReservationStatus.COMPLETED,
                    "actual_check_out_at": now,
                    "paid_total": account.paid_total,
                    "balance_due": Decimal(0),
                    "dirty_room_ids": list(result.dirty_room_ids),
                    "cleaning_task_room_ids": list(result.new_task_room_ids),
                },
                ip_address=command.ip_address,
            )
        )
        events = (
            RealtimeEvent.reservation_changed(
                command.hotel_id, account.reservation_id, ReservationStatus.COMPLETED
            ),
            *(
                RealtimeEvent.room_status_changed(command.hotel_id, room_id, RoomStatus.DIRTY)
                for room_id in result.dirty_room_ids
            ),
            *(
                RealtimeEvent.cleaning_task_changed(
                    command.hotel_id,
                    task.task_id,
                    task.room_id,
                    CleaningTaskStatus.PENDING,
                    (task.location_id,),
                )
                for task in result.new_tasks
            ),
            *(
                RealtimeEvent.notification_created(command.hotel_id, notice.id, notice.user_id)
                for notice in notified
            ),
        )
        return CheckedOut(
            account.reservation_id, result.dirty_room_ids, result.new_task_room_ids, events
        )


def _departure_date(detail: ReservationDetail) -> date | None:
    """The day the last room leaves: the guest is late only after everyone should have left."""
    return max(
        (room.check_out_date for room in detail.rooms if room.released_at is None), default=None
    )
