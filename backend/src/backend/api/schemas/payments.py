from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from backend.api.schemas.check_in import CheckInGuestsRequest
from backend.application.payments import RegisteredPayment, RegisterPaymentCommand
from backend.domain.enums import PaymentConcept, PaymentMethod
from backend.domain.payments import PaymentLine, Receipt


class PaymentLineRequest(BaseModel):
    """Shape only; the rules (amount, reference, cash received) live in `validated_payment_lines`."""

    method: PaymentMethod
    amount: Decimal = Field(allow_inf_nan=False)
    amount_received: Decimal | None = Field(default=None, allow_inf_nan=False)
    reference: str | None = Field(default=None, max_length=200)

    def to_line(self) -> PaymentLine:
        return PaymentLine(self.method, self.amount, self.amount_received, self.reference)


class RegisterPaymentRequest(BaseModel):
    concept: PaymentConcept
    lines: list[PaymentLineRequest]
    # Sent by the check-in screen: the payment may also cover the extra person charge of those people.
    check_in_guests: list[CheckInGuestsRequest] | None = None

    def to_command(
        self, hotel_id: int, user_id: int, reservation_id: int, ip_address: str | None
    ) -> RegisterPaymentCommand:
        return RegisterPaymentCommand(
            hotel_id=hotel_id,
            user_id=user_id,
            reservation_id=reservation_id,
            concept=self.concept,
            lines=[line.to_line() for line in self.lines],
            ip_address=ip_address,
            check_in_guests=(
                None
                if self.check_in_guests is None
                else [room.to_room_guests() for room in self.check_in_guests]
            ),
        )


class ReceiptLineResponse(BaseModel):
    method: PaymentMethod
    amount: Decimal
    amount_received: Decimal | None
    change: Decimal
    reference: str | None


class ReceiptResponse(BaseModel):
    payment_id: int
    reservation_id: int
    receipt_number: str
    hotel_name: str
    location_name: str
    issued_at: datetime
    printed_at: datetime | None
    folio: str
    guest_name: str
    guest_email: str | None
    concept: PaymentConcept
    cashier_name: str
    lines: list[ReceiptLineResponse]
    total: Decimal
    change_total: Decimal
    remaining_balance: Decimal

    @classmethod
    def from_receipt(cls, receipt: Receipt) -> ReceiptResponse:
        return cls(
            payment_id=receipt.payment_id,
            reservation_id=receipt.reservation_id,
            receipt_number=receipt.receipt_number,
            hotel_name=receipt.hotel_name,
            location_name=receipt.location_name,
            issued_at=receipt.issued_at,
            printed_at=receipt.printed_at,
            folio=receipt.folio,
            guest_name=receipt.guest_name,
            guest_email=receipt.guest_email,
            concept=receipt.concept,
            cashier_name=receipt.cashier_name,
            lines=[
                ReceiptLineResponse(
                    method=line.method,
                    amount=line.amount,
                    amount_received=line.amount_received,
                    change=line.change,
                    reference=line.reference,
                )
                for line in receipt.lines
            ],
            total=receipt.total,
            change_total=receipt.change_total,
            remaining_balance=receipt.remaining_balance,
        )


class RegisteredPaymentResponse(ReceiptResponse):
    """The receipt plus whether this payment confirmed the reservation (it covered the deposit)."""

    reservation_confirmed: bool

    @classmethod
    def from_registered(cls, registered: RegisteredPayment) -> RegisteredPaymentResponse:
        return cls(
            **ReceiptResponse.from_receipt(registered.receipt).model_dump(),
            reservation_confirmed=registered.reservation_confirmed,
        )


class ReceiptSentResponse(BaseModel):
    recipient_email: str
