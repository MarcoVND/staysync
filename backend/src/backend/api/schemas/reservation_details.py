from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from backend.application.reservations import ReservationView
from backend.domain.enums import (
    CancellationType,
    PaymentConcept,
    PaymentMethod,
    ReservationSource,
    ReservationStatus,
)
from backend.domain.pagination import Page
from backend.domain.reservations import (
    ReservationAccountSummary,
    ReservationAction,
    ReservationNightDetail,
    ReservationPaymentSummary,
    ReservationRoomDetail,
    ReservationSummary,
    StatusChange,
)


class ReservationSummaryResponse(BaseModel):
    """A row of the list: dates span every room; total, paid and balance come from `v_reservation_account`."""

    id: int
    folio: str
    status: ReservationStatus
    guest_id: int
    guest_name: str
    check_in_date: date | None
    check_out_date: date | None
    room_codes: list[str]
    location_names: list[str]
    hold_expires_at: datetime | None
    total: Decimal
    paid_total: Decimal
    balance_due: Decimal

    @classmethod
    def from_summary(cls, summary: ReservationSummary) -> ReservationSummaryResponse:
        return cls(
            id=summary.id,
            folio=summary.folio,
            status=summary.status,
            guest_id=summary.guest_id,
            guest_name=summary.guest_name,
            check_in_date=summary.check_in_date,
            check_out_date=summary.check_out_date,
            room_codes=list(summary.room_codes),
            location_names=list(summary.location_names),
            hold_expires_at=summary.hold_expires_at,
            total=summary.total,
            paid_total=summary.paid_total,
            balance_due=summary.balance_due,
        )


class ReservationPageResponse(BaseModel):
    items: list[ReservationSummaryResponse]
    total: int
    page: int
    page_size: int

    @classmethod
    def from_page(cls, page: Page[ReservationSummary]) -> ReservationPageResponse:
        return cls(
            items=[ReservationSummaryResponse.from_summary(item) for item in page.items],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
        )


class ReservationNightResponse(BaseModel):
    night: date
    room_rate: Decimal
    extra_persons: int
    extra_person_rate: Decimal
    total: Decimal

    @classmethod
    def from_night(cls, night: ReservationNightDetail) -> ReservationNightResponse:
        return cls(
            night=night.night,
            room_rate=night.room_rate,
            extra_persons=night.extra_persons,
            extra_person_rate=night.extra_person_rate,
            total=night.total,
        )


class ReservationRoomResponse(BaseModel):
    id: int
    room_id: int
    room_code: str
    room_type_name: str
    location_id: int
    location_name: str
    check_in_date: date
    check_out_date: date
    guests_count: int
    released_at: datetime | None
    nights: list[ReservationNightResponse]
    total: Decimal

    @classmethod
    def from_room(cls, room: ReservationRoomDetail) -> ReservationRoomResponse:
        return cls(
            id=room.id,
            room_id=room.room_id,
            room_code=room.room_code,
            room_type_name=room.room_type_name,
            location_id=room.location_id,
            location_name=room.location_name,
            check_in_date=room.check_in_date,
            check_out_date=room.check_out_date,
            guests_count=room.guests_count,
            released_at=room.released_at,
            nights=[ReservationNightResponse.from_night(night) for night in room.nights],
            total=room.total,
        )


class ReservationAccountResponse(BaseModel):
    lodging_total: Decimal
    charges_total: Decimal
    total: Decimal
    deposit_required: Decimal
    deposit_paid: Decimal
    paid_total: Decimal
    balance_due: Decimal

    @classmethod
    def from_account(cls, account: ReservationAccountSummary) -> ReservationAccountResponse:
        return cls(
            lodging_total=account.lodging_total,
            charges_total=account.charges_total,
            total=account.total,
            deposit_required=account.deposit_required,
            deposit_paid=account.deposit_paid,
            paid_total=account.paid_total,
            balance_due=account.balance_due,
        )


class ReservationPaymentLineResponse(BaseModel):
    method: PaymentMethod
    amount: Decimal


class ReservationPaymentResponse(BaseModel):
    payment_id: int
    receipt_number: str
    concept: PaymentConcept
    created_at: datetime
    total: Decimal
    methods: list[PaymentMethod]
    lines: list[ReservationPaymentLineResponse]

    @classmethod
    def from_payment(cls, payment: ReservationPaymentSummary) -> ReservationPaymentResponse:
        return cls(
            payment_id=payment.payment_id,
            receipt_number=payment.receipt_number,
            concept=payment.concept,
            created_at=payment.created_at,
            total=payment.total,
            methods=list(payment.methods),
            lines=[
                ReservationPaymentLineResponse(method=line.method, amount=line.amount)
                for line in payment.lines
            ],
        )


class ReservationDetailResponse(BaseModel):
    """The reservation, the actions its status allows (the screen shows only those) and the hotel time zone."""

    id: int
    folio: str
    status: ReservationStatus
    source: ReservationSource | None
    guest_id: int
    guest_name: str
    guest_phone: str
    guest_email: str | None
    deposit_percentage: Decimal
    hold_expires_at: datetime | None
    confirmed_at: datetime | None
    actual_check_in_at: datetime | None
    actual_check_out_at: datetime | None
    cancellation_type: CancellationType | None
    cancelled_at: datetime | None
    notes: str | None
    created_at: datetime
    hotel_timezone: str
    allowed_actions: list[ReservationAction]
    rollback_target: ReservationStatus | None
    account: ReservationAccountResponse
    rooms: list[ReservationRoomResponse]
    payments: list[ReservationPaymentResponse]

    @classmethod
    def from_view(cls, view: ReservationView) -> ReservationDetailResponse:
        detail = view.detail
        return cls(
            id=detail.id,
            folio=detail.folio,
            status=detail.status,
            source=detail.source,
            guest_id=detail.guest_id,
            guest_name=detail.guest_name,
            guest_phone=detail.guest_phone,
            guest_email=detail.guest_email,
            deposit_percentage=detail.deposit_percentage,
            hold_expires_at=detail.hold_expires_at,
            confirmed_at=detail.confirmed_at,
            actual_check_in_at=detail.actual_check_in_at,
            actual_check_out_at=detail.actual_check_out_at,
            cancellation_type=detail.cancellation_type,
            cancelled_at=detail.cancelled_at,
            notes=detail.notes,
            created_at=detail.created_at,
            hotel_timezone=view.hotel_timezone,
            allowed_actions=list(view.allowed_actions),
            rollback_target=view.rollback_target,
            account=ReservationAccountResponse.from_account(detail.account),
            rooms=[ReservationRoomResponse.from_room(room) for room in detail.rooms],
            payments=[ReservationPaymentResponse.from_payment(item) for item in detail.payments],
        )


class StatusChangeResponse(BaseModel):
    """One row of the history: no author (`changed_by_id` empty) is «Sistema»."""

    id: int
    from_status: ReservationStatus | None
    to_status: ReservationStatus
    is_rollback: bool
    reason: str | None
    changed_at: datetime
    changed_by_id: int | None
    changed_by_name: str | None
    is_system: bool

    @classmethod
    def from_change(cls, change: StatusChange) -> StatusChangeResponse:
        return cls(
            id=change.id,
            from_status=change.from_status,
            to_status=change.to_status,
            is_rollback=change.is_rollback,
            reason=change.reason,
            changed_at=change.changed_at,
            changed_by_id=change.changed_by_id,
            changed_by_name=change.changed_by_name,
            is_system=change.is_system,
        )


class CancelReservationRequest(BaseModel):
    """Cancelling needs the explicit confirmation; the reason is optional (up to 255 characters)."""

    confirmed: bool = False
    reason: str | None = None


class MarkNoShowRequest(BaseModel):
    """No-show needs the explicit confirmation."""

    confirmed: bool = False


class ReservationClosedResponse(BaseModel):
    """The reservation after being cancelled or marked as No-show, and whether the guest was emailed."""

    reservation: ReservationDetailResponse
    guest_notified: bool


class RollbackStatusRequest(BaseModel):
    """Back to the immediate previous status: needs the explicit confirmation and the reason."""

    to_status: ReservationStatus
    reason: str | None = None
    confirmed: bool = False
