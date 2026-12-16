from dataclasses import dataclass

from backend.application.payments.receipt_email import payment_receipt_email
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import FieldValidationError
from backend.domain.ports import AuditLog, EmailQueue, HotelProfileReader, PaymentRepository

GUEST_WITHOUT_EMAIL_MESSAGE = "El huésped no tiene correo registrado; imprime el comprobante"


@dataclass(frozen=True, slots=True)
class SendReceiptByEmailCommand:
    payment_id: int
    user_id: int
    ip_address: str | None = None


class SendReceiptByEmail:
    """Queues the `payment_receipt` email to the guest and audits `receipt_sent` (HU-21, RF-33).

    The guest without an email gets a 422 next to `email`: the receipt is handed over printed.
    The worker sends the email; if the request fails, nothing is queued.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        hotel_profile: HotelProfileReader,
        email_queue: EmailQueue,
        audit_log: AuditLog,
    ) -> None:
        self._payments = payments
        self._hotel_profile = hotel_profile
        self._email_queue = email_queue
        self._audit_log = audit_log

    async def execute(self, command: SendReceiptByEmailCommand) -> str:
        """Returns the address the receipt is sent to."""
        receipt = require_found("receipt", await self._payments.get_receipt(command.payment_id))
        if not receipt.guest_email:
            raise FieldValidationError("email", GUEST_WITHOUT_EMAIL_MESSAGE)
        hotel = require_found("hotel", await self._hotel_profile.get_current())
        await self._email_queue.enqueue(
            payment_receipt_email(receipt, receipt.guest_email, hotel.timezone)
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="receipt_sent",
                entity_type="payment",
                entity_id=command.payment_id,
                new_values={"recipient_email": receipt.guest_email},
                ip_address=command.ip_address,
            )
        )
        return receipt.guest_email
