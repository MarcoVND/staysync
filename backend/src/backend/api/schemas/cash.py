from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from backend.domain.cash import (
    CashCutRow,
    CashShift,
    CashShiftDetail,
    CashShiftSummary,
    ShiftPayment,
)
from backend.domain.enums import PaymentConcept, PaymentMethod
from backend.domain.pagination import Page


class CashShiftResponse(BaseModel):
    id: int
    user_id: int
    location_id: int
    location_name: str
    opening_float: Decimal
    opened_at: datetime
    closed_at: datetime | None
    user_name: str
    counted_cash: Decimal | None
    notes: str | None

    @classmethod
    def from_shift(cls, shift: CashShift) -> CashShiftResponse:
        return cls(
            id=shift.id,
            user_id=shift.user_id,
            location_id=shift.location_id,
            location_name=shift.location_name,
            opening_float=shift.opening_float,
            opened_at=shift.opened_at,
            closed_at=shift.closed_at,
            user_name=shift.user_name,
            counted_cash=shift.counted_cash,
            notes=shift.notes,
        )


class OpenCashShiftRequest(BaseModel):
    """Shape only; the business rules (sign, decimals, active location) live in `OpenCashShift`."""

    location_id: int
    opening_float: Decimal = Field(allow_inf_nan=False)


class CloseCashShiftRequest(BaseModel):
    """Shape only; the business rules (sign, decimals) live in `CloseCashShift`."""

    counted_cash: Decimal = Field(allow_inf_nan=False)
    notes: str | None = Field(default=None, max_length=500)


class CashShiftSummaryResponse(BaseModel):
    opening_float: Decimal
    cash_total: Decimal
    transfer_total: Decimal
    terminal_total: Decimal
    total_collected: Decimal
    expected_cash: Decimal
    counted_cash: Decimal | None
    cash_difference: Decimal | None

    @classmethod
    def from_summary(cls, summary: CashShiftSummary) -> CashShiftSummaryResponse:
        return cls(
            opening_float=summary.opening_float,
            cash_total=summary.cash_total,
            transfer_total=summary.transfer_total,
            terminal_total=summary.terminal_total,
            total_collected=summary.total_collected,
            expected_cash=summary.expected_cash,
            counted_cash=summary.counted_cash,
            cash_difference=summary.cash_difference,
        )


class ShiftPaymentLineResponse(BaseModel):
    method: PaymentMethod
    amount: Decimal


class ShiftPaymentResponse(BaseModel):
    payment_id: int
    receipt_number: str
    created_at: datetime
    reservation_id: int
    folio: str
    concept: PaymentConcept
    lines: list[ShiftPaymentLineResponse]
    total: Decimal

    @classmethod
    def from_payment(cls, payment: ShiftPayment) -> ShiftPaymentResponse:
        return cls(
            payment_id=payment.payment_id,
            receipt_number=payment.receipt_number,
            created_at=payment.created_at,
            reservation_id=payment.reservation_id,
            folio=payment.folio,
            concept=payment.concept,
            lines=[
                ShiftPaymentLineResponse(method=line.method, amount=line.amount)
                for line in payment.lines
            ],
            total=payment.total,
        )


class CashShiftDetailResponse(BaseModel):
    shift: CashShiftResponse
    summary: CashShiftSummaryResponse
    payments: list[ShiftPaymentResponse]

    @classmethod
    def from_detail(cls, detail: CashShiftDetail) -> CashShiftDetailResponse:
        return cls(
            shift=CashShiftResponse.from_shift(detail.shift),
            summary=CashShiftSummaryResponse.from_summary(detail.summary),
            payments=[ShiftPaymentResponse.from_payment(p) for p in detail.payments],
        )


class CashCutResponse(BaseModel):
    shift_id: int
    user_id: int
    user_name: str
    location_id: int
    location_name: str
    opened_at: datetime
    closed_at: datetime
    summary: CashShiftSummaryResponse

    @classmethod
    def from_row(cls, row: CashCutRow) -> CashCutResponse:
        return cls(
            shift_id=row.shift_id,
            user_id=row.user_id,
            user_name=row.user_name,
            location_id=row.location_id,
            location_name=row.location_name,
            opened_at=row.opened_at,
            closed_at=row.closed_at,
            summary=CashShiftSummaryResponse.from_summary(row.summary),
        )


class CashCutPageResponse(BaseModel):
    items: list[CashCutResponse]
    total: int
    page: int
    page_size: int

    @classmethod
    def from_page(cls, page: Page[CashCutRow]) -> CashCutPageResponse:
        return cls(
            items=[CashCutResponse.from_row(item) for item in page.items],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
        )
