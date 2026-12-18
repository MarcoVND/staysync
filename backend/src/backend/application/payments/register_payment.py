from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from backend.application.emails import GuestNotifier
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import format_pesos
from backend.domain.enums import PaymentConcept, ReservationStatus
from backend.domain.errors import FieldValidationError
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
    PaymentRepository,
    ReservationRepository,
)
from backend.domain.reservations import RoomGuests

ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class RegisterPaymentCommand:
    hotel_id: int
    user_id: int
    reservation_id: int
    concept: PaymentConcept
    lines: Sequence[PaymentLine]
    ip_address: str | None = None
    # HU-18: the people the check-in screen shows. The payment may then also cover the extra person
    # charge the check-in will add (see `CheckInAllowance`), so the guest pays before the check-in.
    check_in_guests: Sequence[RoomGuests] | None = None


@dataclass(frozen=True, slots=True)
class RegisteredPayment:
    receipt: Receipt
    reservation_confirmed: bool


class CheckInAllowance(Protocol):
    """What a «Confirmada» reservation will still be charged when it checks in with these people (HU-18)."""

    async def additional_charge_total(
        self, reservation_id: int, guests: Sequence[RoomGuests]
    ) -> Decimal: ...


class RegisterPayment:
    """Charges a reservation with one or several methods and issues the receipt (HU-21, RF-31 to RF-33, RF-36).

    Everything happens in the transaction of the request, in this order:
    1. the user needs an open cash shift (409 `no_open_shift`), which is locked so a close cannot
       happen meanwhile: a closed shift never receives a payment;
    2. the lines are validated: amount above 0, reference in transfer and terminal, cash received
       not below the amount (422 next to `lines.<index>.<field>`);
    3. the reservation is locked (`FOR UPDATE`), so two simultaneous payments cannot exceed the
       balance together, and its account is read: it must be alive (409 `reservation_not_payable`)
       and the total cannot exceed the balance due (422 on `lines`);
    4. the receipt number of the hotel (TEC-11) is taken and the payment saved with the clock time;
    5. if the reservation waited for its deposit and the payment covers it, it becomes `confirmed`
       (`confirmed_at` saved, hold cleared) and the confirmation email is queued when the guest has one.
    The total may exceed the balance by the extra person charge of a check-in in progress
    (`check_in_guests`, only for a «Confirmada» reservation): the charge is added when it checks in.
    Any error rolls everything back, including the receipt number taken.
    """

    def __init__(
        self,
        shifts: CashShiftRepository,
        payments: PaymentRepository,
        reservations: ReservationRepository,
        numbers: DocumentNumberGenerator,
        notifier: GuestNotifier,
        audit_log: AuditLog,
        clock: Clock,
        check_in_allowance: CheckInAllowance | None = None,
    ) -> None:
        self._check_in_allowance = check_in_allowance
        self._shifts = shifts
        self._payments = payments
        self._reservations = reservations
        self._numbers = numbers
        self._notifier = notifier
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: RegisterPaymentCommand) -> RegisteredPayment:
        shift = await self._shifts.lock_open_by_user(command.user_id)
        if shift is None:
            raise NoOpenShiftError
        lines = validated_payment_lines(command.lines)
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        total = sum((line.amount for line in lines), ZERO)
        self._ensure_can_be_charged(account, total, await self._check_in_extra(account, command))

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

    async def _check_in_extra(
        self, account: ReservationAccount, command: RegisterPaymentCommand
    ) -> Decimal:
        if (
            self._check_in_allowance is None
            or command.check_in_guests is None
            or account.status is not ReservationStatus.CONFIRMED
        ):
            return ZERO
        return await self._check_in_allowance.additional_charge_total(
            account.reservation_id, command.check_in_guests
        )

    @staticmethod
    def _ensure_can_be_charged(
        account: ReservationAccount, total: Decimal, check_in_extra: Decimal
    ) -> None:
        if not account.is_payable:
            raise ReservationNotPayableError
        payable = account.balance_due + check_in_extra
        if total > payable:
            raise FieldValidationError(
                "lines",
                f"El total no puede rebasar el saldo pendiente de {format_pesos(payable)}",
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
        await self._notifier.notify_confirmed(account.reservation_id)
