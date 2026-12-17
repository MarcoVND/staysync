from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.access_control import require_module
from backend.api.dependencies import get_find_available_rooms, get_get_availability_calendar
from backend.api.schemas.availability import AvailabilityResponse, CalendarResponse
from backend.application.availability import FindAvailableRooms, GetAvailabilityCalendar
from backend.domain.access import Module
from backend.domain.availability import StayRange

# Whoever manages reservations (manager and receptionist) sees the availability.
router = APIRouter(
    tags=["availability"], dependencies=[Depends(require_module(Module.RESERVATIONS))]
)


@router.get("/disponibilidad", response_model=AvailabilityResponse)
async def find_available_rooms(
    find_available_rooms_use_case: Annotated[FindAvailableRooms, Depends(get_find_available_rooms)],
    check_in: date,
    check_out: date,
    guests: int = 1,
    location_id: int | None = None,
    room_type_id: int | None = None,
    exclude_reservation_id: int | None = None,
) -> AvailabilityResponse:
    """The rooms free for the nights `[check_in, check_out)` that fit `guests`, with rate and estimated total.

    `exclude_reservation_id` (HU-15) does not count that reservation's own rooms as taken, to change its stay.
    """
    result = await find_available_rooms_use_case.execute(
        StayRange.validated(check_in, check_out),
        guests=guests,
        location_id=location_id,
        room_type_id=room_type_id,
        ignoring_reservation_id=exclude_reservation_id,
    )
    return AvailabilityResponse.from_result(result)


@router.get("/calendario", response_model=CalendarResponse)
async def get_availability_calendar(
    get_calendar_use_case: Annotated[
        GetAvailabilityCalendar, Depends(get_get_availability_calendar)
    ],
    check_in: date,
    check_out: date,
    location_id: int | None = None,
    room_type_id: int | None = None,
) -> CalendarResponse:
    """Every active room by location with the reservations that hold it in `[check_in, check_out)`."""
    calendar = await get_calendar_use_case.execute(
        StayRange.validated(check_in, check_out),
        location_id=location_id,
        room_type_id=room_type_id,
    )
    return CalendarResponse.from_calendar(calendar)
