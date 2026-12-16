from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from backend.api.schemas.rooms import RoomLocationResponse, RoomTypeSummaryResponse
from backend.application.availability import AvailabilityCalendar, AvailabilityResult
from backend.domain.availability import RoomBooking
from backend.domain.enums import ReservationStatus, RoomStatus


class AvailableRoomResponse(BaseModel):
    """A free room. `nightly_rate` is the average night (people included); `estimated_total` is exact."""

    id: int
    code: str
    location: RoomLocationResponse
    room_type: RoomTypeSummaryResponse
    included_capacity: int
    max_capacity: int
    nightly_rate: Decimal
    estimated_total: Decimal


class AvailabilityResponse(BaseModel):
    check_in: date
    check_out: date
    nights: int
    guests: int
    rooms: list[AvailableRoomResponse]

    @classmethod
    def from_result(cls, result: AvailabilityResult) -> AvailabilityResponse:
        return cls(
            check_in=result.stay.check_in,
            check_out=result.stay.check_out,
            nights=result.stay.nights,
            guests=result.guests,
            rooms=[
                AvailableRoomResponse(
                    id=available.room.id,
                    code=available.room.code,
                    location=RoomLocationResponse(
                        id=available.room.location.id, name=available.room.location.name
                    ),
                    room_type=RoomTypeSummaryResponse(
                        id=available.room.room_type.id,
                        name=available.room.room_type.name,
                        category=available.room.room_type.category,
                    ),
                    included_capacity=available.room_type.included_capacity,
                    max_capacity=available.room_type.max_capacity,
                    nightly_rate=available.nightly_rate,
                    estimated_total=available.estimated_total,
                )
                for available in result.rooms
            ],
        )


class CalendarBookingResponse(BaseModel):
    reservation_id: int
    folio: str
    status: ReservationStatus
    guest_name: str
    check_in: date
    check_out: date

    @classmethod
    def from_booking(cls, booking: RoomBooking) -> CalendarBookingResponse:
        return cls(
            reservation_id=booking.reservation_id,
            folio=booking.folio,
            status=booking.status,
            guest_name=booking.guest_name,
            check_in=booking.check_in,
            check_out=booking.check_out,
        )


class CalendarRoomResponse(BaseModel):
    id: int
    code: str
    room_type: RoomTypeSummaryResponse
    status: RoomStatus
    is_out_of_service: bool
    bookings: list[CalendarBookingResponse]


class CalendarLocationResponse(BaseModel):
    id: int
    name: str
    rooms: list[CalendarRoomResponse]


class CalendarResponse(BaseModel):
    check_in: date
    check_out: date
    locations: list[CalendarLocationResponse]

    @classmethod
    def from_calendar(cls, calendar: AvailabilityCalendar) -> CalendarResponse:
        return cls(
            check_in=calendar.stay.check_in,
            check_out=calendar.stay.check_out,
            locations=[
                CalendarLocationResponse(
                    id=location.id,
                    name=location.name,
                    rooms=[
                        CalendarRoomResponse(
                            id=entry.room.id,
                            code=entry.room.code,
                            room_type=RoomTypeSummaryResponse(
                                id=entry.room.room_type.id,
                                name=entry.room.room_type.name,
                                category=entry.room.room_type.category,
                            ),
                            status=entry.room.status,
                            is_out_of_service=entry.room.status is RoomStatus.OUT_OF_SERVICE,
                            bookings=[
                                CalendarBookingResponse.from_booking(booking)
                                for booking in entry.bookings
                            ],
                        )
                        for entry in location.rooms
                    ],
                )
                for location in calendar.locations
            ],
        )
