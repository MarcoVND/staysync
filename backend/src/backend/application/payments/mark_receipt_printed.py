from dataclasses import dataclass

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.payments import Receipt
from backend.domain.ports import AuditLog, Clock, PaymentRepository


@dataclass(frozen=True, slots=True)
class MarkReceiptPrintedCommand:
    payment_id: int
    user_id: int
    ip_address: str | None = None


class MarkReceiptPrinted:
    """Saves when the receipt was printed (`printed_at`) and audits `receipt_printed` (HU-21, RF-33)."""

    def __init__(self, payments: PaymentRepository, audit_log: AuditLog, clock: Clock) -> None:
        self._payments = payments
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: MarkReceiptPrintedCommand) -> Receipt:
        require_found("receipt", await self._payments.get_receipt(command.payment_id))
        await self._payments.mark_printed(command.payment_id, self._clock.now())
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="receipt_printed",
                entity_type="payment",
                entity_id=command.payment_id,
                ip_address=command.ip_address,
            )
        )
        return require_found("receipt", await self._payments.get_receipt(command.payment_id))
