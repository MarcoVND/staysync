from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from backend.api.schemas.reservation_charges import ReservationChargeResponse
from backend.api.schemas.reservation_details import (
    ReservationAccountResponse,
    ReservationPaymentResponse,
    ReservationRoomResponse,
)
from backend.application.reservations import AccountStatement, CheckedOut
from backend.domain.enums import ReservationStatus
from backend.domain.reservations import LateCheckoutSuggestion


class LateCheckoutSuggestionResponse(BaseModel):
    """The catalog charge the screen offers (Agregar / Ignorar); the system never adds it by itself."""

    extra_charge_type_id: int
    name: str
    suggested_amount: Decimal

    @classmethod
    def from_suggestion(cls, suggestion: LateCheckoutSuggestion) -> LateCheckoutSuggestionResponse:
        return cls(
            extra_charge_type_id=suggestion.extra_charge_type_id,
            name=suggestion.name,
            suggested_amount=suggestion.suggested_amount,
        )


class AccountStatementResponse(BaseModel):
    """Lodging per night and room, extra charges, payments with their methods and the totals of `v_reservation_account`."""

    reservation_id: int
    folio: str
    status: ReservationStatus
    guest_name: str
    hotel_timezone: str
    actual_check_out_at: datetime | None
    rooms: list[ReservationRoomResponse]
    charges: list[ReservationChargeResponse]
    payments: list[ReservationPaymentResponse]
    account: ReservationAccountResponse
    late_checkout_suggestion: LateCheckoutSuggestionResponse | None

    @classmethod
    def from_statement(cls, statement: AccountStatement) -> AccountStatementResponse:
        detail = statement.detail
        suggestion = statement.late_checkout_suggestion
        return cls(
            reservation_id=detail.id,
            folio=detail.folio,
            status=detail.status,
            guest_name=detail.guest_name,
            hotel_timezone=statement.hotel_timezone,
            actual_check_out_at=detail.actual_check_out_at,
            rooms=[
                ReservationRoomResponse.from_room(room)
                for room in detail.rooms
                if room.released_at is None
            ],
            charges=[ReservationChargeResponse.from_charge(charge) for charge in statement.charges],
            payments=[ReservationPaymentResponse.from_payment(item) for item in detail.payments],
            account=ReservationAccountResponse.from_account(detail.account),
            late_checkout_suggestion=(
                LateCheckoutSuggestionResponse.from_suggestion(suggestion) if suggestion else None
            ),
        )


class CheckedOutResponse(BaseModel):
    reservation_id: int
    status: ReservationStatus
    dirty_room_ids: list[int]
    cleaning_task_room_ids: list[int]

    @classmethod
    def from_checked_out(cls, checked_out: CheckedOut) -> CheckedOutResponse:
        return cls(
            reservation_id=checked_out.reservation_id,
            status=ReservationStatus.COMPLETED,
            dirty_room_ids=list(checked_out.dirty_room_ids),
            cleaning_task_room_ids=list(checked_out.new_task_room_ids),
        )
