from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from backend.application.rates import StayQuote, build_stay_quote
from backend.application.shared.require_found import require_found
from backend.domain.availability import (
    StayRange,
    group_by_room,
    is_room_available,
    validated_guests,
)
from backend.domain.errors import FieldValidationError, InvalidReferenceError, RoomNotAvailableError
from backend.domain.ports import (
    Clock,
    HotelPoliciesRepository,
    RoomBookingRepository,
    RoomRepository,
    RoomTypeRepository,
    SeasonRepository,
)
from backend.domain.reservations import (
    NewReservationNight,
    NewReservationRoom,
    deposit_required,
    ensure_guests_fit,
    extra_persons,
    hold_expiration,
)
from backend.domain.room_types import RoomType
from backend.domain.rooms import Room

MAX_ROOMS_PER_RESERVATION = 20
ROOMS_REQUIRED_MESSAGE = "Elige al menos una habitación"
ROOMS_TOO_MANY_MESSAGE = (
    f"Una reservación no puede pasar de {MAX_ROOMS_PER_RESERVATION} habitaciones"
)
ROOMS_REPEATED_MESSAGE = "Una habitación no puede repetirse en la reservación"
CHECK_IN_IN_THE_PAST_MESSAGE = "La entrada no puede ser anterior a hoy"


@dataclass(frozen=True, slots=True)
class RoomRequest:
    """A room asked for, with how many people sleep in it."""

    room_id: int
    guests: int


@dataclass(frozen=True, slots=True)
class PlannedRoom:
    room: Room
    room_type: RoomType
    guests: int
    quote: StayQuote

    @property
    def extra_persons(self) -> int:
        return extra_persons(self.room_type, self.guests)

    @property
    def total(self) -> Decimal:
        return self.quote.total


@dataclass(frozen=True, slots=True)
class ReservationPlan:
    """What a reservation would cost and until when it is held: the quote HU-13 shows and then saves."""

    stay: StayRange
    rooms: tuple[PlannedRoom, ...]
    deposit_percentage: Decimal
    hold_hours: int
    hold_expires_at: datetime

    @property
    def total(self) -> Decimal:
        return sum((room.total for room in self.rooms), Decimal(0))

    @property
    def deposit_required(self) -> Decimal:
        return deposit_required(self.total, self.deposit_percentage)

    @property
    def room_ids(self) -> list[int]:
        return sorted(room.room.id for room in self.rooms)

    def to_new_rooms(self) -> tuple[NewReservationRoom, ...]:
        """The rooms as the repository stores them, each night with its price frozen."""
        return tuple(
            NewReservationRoom(
                room_id=planned.room.id,
                check_in=self.stay.check_in,
                check_out=self.stay.check_out,
                guests=planned.guests,
                nights=tuple(
                    NewReservationNight(
                        night=night.night,
                        season_id=night.season_id,
                        room_rate=night.room_rate,
                        extra_persons=night.extra_persons,
                        extra_person_rate=night.extra_person_rate,
                    )
                    for night in planned.quote.nights
                ),
            )
            for planned in self.rooms
        )


class ReservationPlanner:
    """Prices the rooms of a stay with the rate service and the policies of the hotel (RF-17).

    The single place where the quote and the creation of a reservation agree: both build the plan
    here and both check availability with the availability rule of HU-12 (`is_room_available`).
    """

    def __init__(
        self,
        rooms: RoomRepository,
        room_types: RoomTypeRepository,
        seasons: SeasonRepository,
        policies: HotelPoliciesRepository,
        bookings: RoomBookingRepository,
        clock: Clock,
    ) -> None:
        self._rooms = rooms
        self._room_types = room_types
        self._seasons = seasons
        self._policies = policies
        self._bookings = bookings
        self._clock = clock

    async def plan(self, stay: StayRange, requests: Sequence[RoomRequest]) -> ReservationPlan:
        """Validates the request and prices every room night by night; raises FieldValidationError (422)."""
        policies = require_found("policies", await self._policies.get()).values
        self._ensure_not_in_the_past(stay, policies.timezone)
        self._ensure_rooms_are_listed_once(requests)
        seasons = await self._seasons.list_active_covering(stay.check_in, stay.last_night)
        planned = []
        for request in requests:
            guests = validated_guests(request.guests)
            room = await self._room(request.room_id)
            room_type = require_found(
                "room_type", await self._room_types.get_by_id(room.room_type.id)
            )
            ensure_guests_fit(room_type, room.code, guests)
            quote = build_stay_quote(room_type, seasons, stay.check_in, stay.check_out, guests)
            planned.append(PlannedRoom(room, room_type, guests, quote))
        return ReservationPlan(
            stay=stay,
            rooms=tuple(planned),
            deposit_percentage=policies.deposit_percentage,
            hold_hours=policies.hold_hours,
            hold_expires_at=hold_expiration(self._clock.now(), policies.hold_hours),
        )

    async def ensure_rooms_are_free(
        self, plan: ReservationPlan, ignoring_reservation_id: int | None = None
    ) -> None:
        """Raises RoomNotAvailableError (409) naming the rooms that cannot be booked for the stay.

        `ignoring_reservation_id` is the reservation being changed (HU-15): its own current rooms do
        not block the new stay, so it can keep a room with dates that overlap its old ones.

        To make it final, lock the rooms first (`RoomBookingRepository.lock_rooms`): the bookings are
        read after the lock, so a reservation that committed a moment ago is seen.
        """
        bookings = group_by_room(
            [
                booking
                for booking in await self._bookings.list_holding(
                    plan.stay.check_in, plan.stay.check_out
                )
                if booking.reservation_id != ignoring_reservation_id
            ]
        )
        taken = [
            planned.room.id
            for planned in plan.rooms
            if not is_room_available(
                planned.room,
                planned.room_type,
                bookings.get(planned.room.id, ()),
                plan.stay,
                planned.guests,
            )
        ]
        if taken:
            raise RoomNotAvailableError(taken)

    async def _room(self, room_id: int) -> Room:
        room = await self._rooms.get_by_id(room_id)
        if room is None:
            raise InvalidReferenceError("rooms")
        return room

    def _ensure_not_in_the_past(self, stay: StayRange, timezone: str) -> None:
        today = self._clock.now().astimezone(ZoneInfo(timezone)).date()
        if stay.check_in < today:
            raise FieldValidationError("check_in", CHECK_IN_IN_THE_PAST_MESSAGE)

    @staticmethod
    def _ensure_rooms_are_listed_once(requests: Sequence[RoomRequest]) -> None:
        if not requests:
            raise FieldValidationError("rooms", ROOMS_REQUIRED_MESSAGE)
        if len(requests) > MAX_ROOMS_PER_RESERVATION:
            raise FieldValidationError("rooms", ROOMS_TOO_MANY_MESSAGE)
        if len({request.room_id for request in requests}) != len(requests):
            raise FieldValidationError("rooms", ROOMS_REPEATED_MESSAGE)
