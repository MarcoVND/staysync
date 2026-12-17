from datetime import datetime
from decimal import Decimal

from pydantic import AwareDatetime, BaseModel, Field

from backend.api.schemas.reservation_details import ReservationDetailResponse
from backend.application.reservations import (
    CheckedIn,
    CheckInCommand,
    CheckInQuote,
    CheckInRoomQuote,
    QuoteCheckInCommand,
)
from backend.domain.enums import IdDocumentType
from backend.domain.reservations import RoomGuests, RoomOutOfServiceError


class CheckInGuestsRequest(BaseModel):
    """The people of a room at the check-in: shape only, the rules live in the check-in."""

    reservation_room_id: int
    guests: int

    def to_room_guests(self) -> RoomGuests:
        return RoomGuests(self.reservation_room_id, self.guests)


class QuoteCheckInRequest(BaseModel):
    """The people per room; a room left out keeps the people it was booked with."""

    rooms: list[CheckInGuestsRequest] = Field(default_factory=list)

    def to_command(self, reservation_id: int) -> QuoteCheckInCommand:
        return QuoteCheckInCommand(reservation_id, [room.to_room_guests() for room in self.rooms])


class CheckInRequest(QuoteCheckInRequest):
    id_document_type: IdDocumentType
    id_document_number: str = Field(max_length=200)  # the real limit (40) answers in Spanish
    arrived_at: AwareDatetime | None = None  # now when missing

    def to_check_in_command(
        self, hotel_id: int, user_id: int, reservation_id: int, ip_address: str | None
    ) -> CheckInCommand:
        return CheckInCommand(
            hotel_id=hotel_id,
            user_id=user_id,
            reservation_id=reservation_id,
            id_document_type=self.id_document_type,
            id_document_number=self.id_document_number,
            guests=[room.to_room_guests() for room in self.rooms],
            arrived_at=self.arrived_at,
            ip_address=ip_address,
        )


class CheckInRoomQuoteResponse(BaseModel):
    reservation_room_id: int
    room_id: int
    room_code: str
    room_type_name: str
    guests: int
    booked_guests: int
    included_capacity: int
    max_capacity: int
    additional_persons: int
    nights: int
    extra_person_price: Decimal
    additional_amount: Decimal
    is_out_of_service: bool

    @classmethod
    def from_room(cls, room: CheckInRoomQuote) -> CheckInRoomQuoteResponse:
        return cls(
            reservation_room_id=room.reservation_room_id,
            room_id=room.room_id,
            room_code=room.room_code,
            room_type_name=room.room_type_name,
            guests=room.guests,
            booked_guests=room.booked_guests,
            included_capacity=room.included_capacity,
            max_capacity=room.max_capacity,
            additional_persons=room.additional_persons,
            nights=room.nights,
            extra_person_price=room.extra_person_price,
            additional_amount=room.additional_amount,
            is_out_of_service=room.is_out_of_service,
        )


class CheckInQuoteResponse(BaseModel):
    """People, extra person charge and the account the check-in would leave; nothing is saved."""

    reservation_id: int
    rooms: list[CheckInRoomQuoteResponse]
    additional_charge_total: Decimal
    lodging_total: Decimal
    charges_total: Decimal
    total: Decimal
    paid_total: Decimal
    balance_due: Decimal
    # Rooms «Fuera de servicio»: the screen says so and keeps «Completar check-in» disabled.
    out_of_service_room_codes: list[str]
    blocking_message: str | None

    @classmethod
    def from_quote(cls, quote: CheckInQuote) -> CheckInQuoteResponse:
        return cls(
            reservation_id=quote.reservation_id,
            rooms=[CheckInRoomQuoteResponse.from_room(room) for room in quote.rooms],
            additional_charge_total=quote.additional_charge_total,
            lodging_total=quote.lodging_total,
            charges_total=quote.charges_total + quote.additional_charge_total,
            total=quote.total,
            paid_total=quote.paid_total,
            balance_due=quote.balance_due,
            out_of_service_room_codes=list(quote.out_of_service_room_codes),
            blocking_message=(
                RoomOutOfServiceError(quote.out_of_service_room_codes).message
                if quote.out_of_service_room_codes
                else None
            ),
        )


class CheckedInResponse(BaseModel):
    reservation: ReservationDetailResponse
    arrived_at: datetime
    additional_charge_total: Decimal

    @classmethod
    def from_checked_in(
        cls, checked_in: CheckedIn, reservation: ReservationDetailResponse
    ) -> CheckedInResponse:
        return cls(
            reservation=reservation,
            arrived_at=checked_in.arrived_at,
            additional_charge_total=checked_in.quote.additional_charge_total,
        )
