from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from backend.api.schemas.guests import GuestResponse, NewGuestRequest
from backend.api.schemas.rooms import RoomLocationResponse, RoomTypeSummaryResponse
from backend.api.schemas.seasons import NightQuoteResponse
from backend.application.reservations import (
    CreatedReservation,
    ModifiedReservation,
    PlannedRoom,
    ReservationPlan,
    RoomRequest,
    StayChangeQuote,
)
from backend.domain.enums import ReservationSource, ReservationStatus
from backend.domain.reservations import ReschedulingWindow


class ReservationRoomRequest(BaseModel):
    """A room of the reservation and the people who sleep in it."""

    room_id: int
    guests: int

    def to_request(self) -> RoomRequest:
        return RoomRequest(room_id=self.room_id, guests=self.guests)


class QuoteReservationRequest(BaseModel):
    check_in: date
    check_out: date
    rooms: list[ReservationRoomRequest]


class CreateReservationRequest(QuoteReservationRequest):
    """The stay plus the guest (a registered one by `guest_id`, or the data of a new one) and the channel."""

    source: ReservationSource
    guest_id: int | None = None
    guest: NewGuestRequest | None = None


class QuotedRoomResponse(BaseModel):
    room_id: int
    code: str
    location: RoomLocationResponse
    room_type: RoomTypeSummaryResponse
    guests: int
    included_capacity: int
    max_capacity: int
    extra_persons: int
    exceeds_included_capacity: bool
    nights: list[NightQuoteResponse]
    total: Decimal

    @classmethod
    def from_planned(cls, planned: PlannedRoom) -> QuotedRoomResponse:
        room = planned.room
        return cls(
            room_id=room.id,
            code=room.code,
            location=RoomLocationResponse(id=room.location.id, name=room.location.name),
            room_type=RoomTypeSummaryResponse(
                id=room.room_type.id, name=room.room_type.name, category=room.room_type.category
            ),
            guests=planned.guests,
            included_capacity=planned.room_type.included_capacity,
            max_capacity=planned.room_type.max_capacity,
            extra_persons=planned.extra_persons,
            exceeds_included_capacity=planned.extra_persons > 0,
            nights=[
                NightQuoteResponse(
                    night=night.night,
                    room_rate=night.room_rate,
                    season_id=night.season_id,
                    season_name=night.season_name,
                    extra_persons=night.extra_persons,
                    extra_person_rate=night.extra_person_rate,
                    total=night.total,
                )
                for night in planned.quote.nights
            ],
            total=planned.total,
        )


class ReservationQuoteResponse(BaseModel):
    """What the reservation would cost: per room and night, the total, the deposit and when the hold ends."""

    check_in: date
    check_out: date
    nights: int
    rooms: list[QuotedRoomResponse]
    total: Decimal
    deposit_percentage: Decimal
    deposit_required: Decimal
    hold_hours: int
    hold_expires_at: datetime

    @classmethod
    def from_plan(cls, plan: ReservationPlan) -> ReservationQuoteResponse:
        return cls(
            check_in=plan.stay.check_in,
            check_out=plan.stay.check_out,
            nights=plan.stay.nights,
            rooms=[QuotedRoomResponse.from_planned(planned) for planned in plan.rooms],
            total=plan.total,
            deposit_percentage=plan.deposit_percentage,
            deposit_required=plan.deposit_required,
            hold_hours=plan.hold_hours,
            hold_expires_at=plan.hold_expires_at,
        )


class CreatedReservationResponse(ReservationQuoteResponse):
    id: int
    folio: str
    status: ReservationStatus
    source: ReservationSource
    guest: GuestResponse

    @classmethod
    def from_created(cls, created: CreatedReservation) -> CreatedReservationResponse:
        quote = ReservationQuoteResponse.from_plan(created.plan)
        return cls(
            **quote.model_dump(),
            id=created.id,
            folio=created.folio,
            status=created.status,
            source=created.source,
            guest=GuestResponse.from_guest(created.guest),
        )


class StayChangeQuoteResponse(BaseModel):
    """A change of stay: the new rooms and nights, and how the total and the deposit compare with the current ones."""

    check_in: date
    check_out: date
    nights: int
    rooms: list[QuotedRoomResponse]
    deposit_percentage: Decimal
    previous_total: Decimal
    new_total: Decimal
    difference: Decimal
    previous_deposit_required: Decimal
    new_deposit_required: Decimal
    paid_total: Decimal
    deposit_shortfall: Decimal

    @classmethod
    def from_quote(cls, quote: StayChangeQuote) -> StayChangeQuoteResponse:
        plan, comparison = quote.plan, quote.comparison
        return cls(
            check_in=plan.stay.check_in,
            check_out=plan.stay.check_out,
            nights=plan.stay.nights,
            rooms=[QuotedRoomResponse.from_planned(planned) for planned in plan.rooms],
            deposit_percentage=plan.deposit_percentage,
            previous_total=comparison.previous_total,
            new_total=comparison.new_total,
            difference=comparison.difference,
            previous_deposit_required=comparison.previous_deposit_required,
            new_deposit_required=comparison.new_deposit_required,
            paid_total=comparison.paid_total,
            deposit_shortfall=comparison.deposit_shortfall,
        )


class ModifiedReservationResponse(StayChangeQuoteResponse):
    status: ReservationStatus
    guest_notified: bool

    @classmethod
    def from_modified(cls, modified: ModifiedReservation) -> ModifiedReservationResponse:
        quote = StayChangeQuoteResponse.from_quote(modified.change.quote)
        return cls(
            **quote.model_dump(),
            status=modified.change.status,
            guest_notified=modified.guest_notified,
        )


class ReschedulingWindowResponse(BaseModel):
    """Until when the deposit allows rescheduling and which dates the calendar may offer.

    The validity limits every night of the new stay: `latest_check_out` is the day after the deadline,
    so the last night is the deadline itself. `earliest_check_in` is today at the hotel.
    When `is_within_validity` is false the screen blocks the form.
    """

    confirmed_at: datetime
    deadline: date
    is_within_validity: bool
    earliest_check_in: date
    latest_check_out: date

    @classmethod
    def from_window(cls, window: ReschedulingWindow) -> ReschedulingWindowResponse:
        return cls(
            confirmed_at=window.confirmed_at,
            deadline=window.deadline,
            is_within_validity=not window.is_expired,
            earliest_check_in=window.earliest_check_in,
            latest_check_out=window.latest_check_out,
        )
