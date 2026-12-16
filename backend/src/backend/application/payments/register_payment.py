from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from backend.application.payments.receipt_email import format_pesos
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import NewEmail, format_date
from backend.domain.enums import EmailType, PaymentConcept, ReservationStatus
from backend.domain.errors import FieldValidationError, InvalidReferenceError
from backend.domain.payments import (
    NewPayment,
    NoOpenShiftError,
    PaymentLine,
    Receipt,
    ReservationAccount,
    ReservationNotPayableError,
    validated_payment_lines,
)
from backend.domain.ports import (
    AuditLog,
    CashShiftRepository,
    Clock,
    DocumentNumberGenerator,
    EmailQueue,
    GuestRepository,
    PaymentRepository,
    ReservationRepository,
)

ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class RegisterPaymentCommand:
    hotel_id: int
    user_id: int
    reservation_id: int
    concept: PaymentConcept
    lines: Sequence[PaymentLine]
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class RegisteredPayment:
    receipt: Receipt
    reservation_confirmed: bool


class RegisterPayment:
    """Charges a reservation with one or several methods and issues the receipt (HU-21, RF-31 to RF-33, RF-36).

    Everything happens in the transaction of the request, in this order:
    1. the user needs an open cash shift (409 `no_open_shift`);
    2. the lines are validated: amount above 0, reference in transfer and terminal, cash received
       not below the amount (422 next to `lines.<index>.<field>`);
    3. the reservation is locked (`FOR UPDATE`), so two simultaneous payments cannot exceed the
       balance together, and its account is read: it must be alive (409 `reservation_not_payable`)
       and the total cannot exceed the balance due (422 on `lines`);
    4. the receipt number of the hotel (TEC-11) is taken and the payment saved with the clock time;
    5. if the reservation waited for its deposit and the payment covers it, it becomes `confirmed`
       (`confirmed_at` saved, hold cleared) and the confirmation email is queued when the guest has one.
    Any error rolls everything back, including the receipt number taken.
    """

    def __init__(
        self,
        shifts: CashShiftRepository,
        payments: PaymentRepository,
        reservations: ReservationRepository,
        guests: GuestRepository,
        numbers: DocumentNumberGenerator,
        email_queue: EmailQueue,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._shifts = shifts
        self._payments = payments
        self._reservations = reservations
        self._guests = guests
        self._numbers = numbers
        self._email_queue = email_queue
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: RegisterPaymentCommand) -> RegisteredPayment:
        shift = await self._shifts.get_open_by_user(command.user_id)
        if shift is None:
            raise NoOpenShiftError
        lines = validated_payment_lines(command.lines)
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        total = sum((line.amount for line in lines), ZERO)
        self._ensure_can_be_charged(account, total)

        now = self._clock.now()
        receipt_number = await self._numbers.next_receipt_number(command.hotel_id)
        payment_id = await self._payments.add(
            NewPayment(
                reservation_id=account.reservation_id,
                cash_shift_id=shift.id,
                concept=command.concept,
                receipt_number=receipt_number,
                created_at=now,
                lines=lines,
            )
        )
        actor = AuditActor.hotel_user(command.user_id)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="payment_registered",
                entity_type="payment",
                entity_id=payment_id,
                new_values={
                    "receipt_number": receipt_number,
                    "reservation_id": account.reservation_id,
                    "concept": command.concept,
                    "total": total,
                    "methods": [line.method for line in lines],
                },
                ip_address=command.ip_address,
            )
        )
        confirmed = account.is_confirmed_by(total)
        if confirmed:
            await self._confirm(account, command, actor, now)
        receipt = require_found("payment", await self._payments.get_receipt(payment_id))
        return RegisteredPayment(receipt=receipt, reservation_confirmed=confirmed)

    @staticmethod
    def _ensure_can_be_charged(account: ReservationAccount, total: Decimal) -> None:
        if not account.is_payable:
            raise ReservationNotPayableError
        if total > account.balance_due:
            raise FieldValidationError(
                "lines",
                f"El total no puede rebasar el saldo pendiente de {format_pesos(account.balance_due)}",
            )

    async def _confirm(
        self,
        account: ReservationAccount,
        command: RegisterPaymentCommand,
        actor: AuditActor,
        confirmed_at: datetime,
    ) -> None:
        await self._reservations.confirm(account.reservation_id, confirmed_at, command.user_id)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="reservation_confirmed",
                entity_type="reservation",
                entity_id=account.reservation_id,
                old_values={"status": ReservationStatus.PENDING_DEPOSIT},
                new_values={"status": ReservationStatus.CONFIRMED},
                ip_address=command.ip_address,
            )
        )
        guest = await self._guests.get_by_id(account.guest_id)
        if guest is None:
            raise InvalidReferenceError("guest_id")
        if guest.email:
            # HU-29 completes the confirmation message; the queue and the template already exist.
            await self._email_queue.enqueue(
                NewEmail(
                    email_type=EmailType.RESERVATION_CONFIRMED,
                    recipient_email=guest.email,
                    template_data={
                        "guest_name": guest.full_name,
                        "folio": account.folio,
                        "check_in_date": format_date(account.check_in_date),
                        "check_out_date": format_date(account.check_out_date),
                    },
                    reservation_id=account.reservation_id,
                )
            )
