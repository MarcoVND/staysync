from dataclasses import dataclass
from datetime import datetime

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import ReservationStatus
from backend.domain.errors import FieldValidationError
from backend.domain.ports import (
    AuditLog,
    Clock,
    HotelPoliciesRepository,
    PaymentRepository,
    ReservationRepository,
)
from backend.domain.reservations import (
    InvalidStatusRollbackError,
    hold_expiration,
    previous_status,
)

MAX_REASON_LENGTH = 255  # column `reservation_status_history.reason`
REASON_REQUIRED_MESSAGE = "Escribe el motivo del regreso de estado"
REASON_TOO_LONG_MESSAGE = f"El motivo admite máximo {MAX_REASON_LENGTH} caracteres"
CONFIRMATION_REQUIRED_MESSAGE = "Confirma que quieres regresar la reservación a un estado anterior"


@dataclass(frozen=True, slots=True)
class RollbackStatusCommand:
    user_id: int
    reservation_id: int
    to_status: ReservationStatus
    reason: str | None
    confirmed: bool
    ip_address: str | None = None


class RollbackReservationStatus:
    """Takes a reservation back to its immediate previous status, with an explicit confirmation and a reason (HU-14, RF-18).

    In the transaction of the request, in this order:
    1. the confirmation and the reason are required (422 on `confirmed` and `reason`);
    2. the reservation is locked (`FOR UPDATE`, the same lock a payment takes) and its account read;
    3. only the immediate previous status of the stay flow is valid (409 `invalid_status_rollback`):
       «Cancelada» and «No-show» are final, because going back would take the released rooms again;
    4. the status is saved with `is_rollback` and the reason in the history, and the audit log
       records `reservation_status_rolled_back`.
    Back to «Pendiente de anticipo» the confirmation is cleared and a deposit still not covered gets a
    new hold of the hotel policy (counted from now); with the deposit already covered there is no
    hold, so the scheduled task never cancels a reservation that has its deposit paid.

    Returns the ids of the rooms that went back to «Disponible» (rolling back from «En estancia»), so the
    API can announce their new status.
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

    async def execute(self, command: RollbackStatusCommand) -> tuple[int, ...]:
        reason = self._validated_reason(command)
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        current = account.status
        if previous_status(current) is not command.to_status:
            raise InvalidStatusRollbackError(current, command.to_status)

        now = self._clock.now()
        hold_expires_at = None
        if command.to_status is ReservationStatus.PENDING_DEPOSIT:
            hold_expires_at = await self._new_hold(
                account.paid_total >= account.deposit_required, now
            )
        freed_room_ids = await self._reservations.rollback_status(
            command.reservation_id,
            current,
            command.to_status,
            reason,
            command.user_id,
            now,
            hold_expires_at,
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_status_rolled_back",
                entity_type="reservation",
                entity_id=command.reservation_id,
                old_values={"status": current},
                new_values={"status": command.to_status, "reason": reason},
                ip_address=command.ip_address,
            )
        )
        return freed_room_ids

    @staticmethod
    def _validated_reason(command: RollbackStatusCommand) -> str:
        if not command.confirmed:
            raise FieldValidationError("confirmed", CONFIRMATION_REQUIRED_MESSAGE)
        reason = (command.reason or "").strip()
        if not reason:
            raise FieldValidationError("reason", REASON_REQUIRED_MESSAGE)
        if len(reason) > MAX_REASON_LENGTH:
            raise FieldValidationError("reason", REASON_TOO_LONG_MESSAGE)
        return reason

    async def _new_hold(self, deposit_is_covered: bool, now: datetime) -> datetime | None:
        if deposit_is_covered:
            return None
        policies = require_found("policies", await self._policies.get())
        return hold_expiration(now, policies.values.hold_hours)
