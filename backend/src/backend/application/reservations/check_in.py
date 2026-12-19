from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.application.reservations.get_reservation import DEFAULT_TIMEZONE
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.availability import validated_guests
from backend.domain.enums import IdDocumentType, ReservationStatus, RoomStatus
from backend.domain.errors import FieldValidationError
from backend.domain.ports import (
    AuditLog,
    CheckInRepository,
    Clock,
    HotelPoliciesRepository,
    PaymentRepository,
    ReservationReader,
    RoomRepository,
    RoomTypeRepository,
)
from backend.domain.realtime import RealtimeEvent
from backend.domain.reservations import (
    BalanceDueError,
    CheckInRecord,
    IdDocument,
    NewReservationCharge,
    ReservationDetail,
    ReservationRoomDetail,
    RoomGuests,
    RoomOutOfServiceError,
    additional_persons,
    ensure_can_check_in,
    ensure_guests_fit,
    hotel_local_date,
    validated_arrival,
)

ZERO = Decimal("0.00")
ROOM_NOT_IN_RESERVATION_MESSAGE = "La habitación no pertenece a la reservación"
ROOM_REPEATED_MESSAGE = "Una habitación no puede repetirse"


@dataclass(frozen=True, slots=True)
class CheckInRoomQuote:
    """One room of the check-in: the people that arrive and what the extra ones cost."""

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
    is_out_of_service: bool

    @property
    def additional_amount(self) -> Decimal:
        return self.additional_persons * self.nights * self.extra_person_price


@dataclass(frozen=True, slots=True)
class CheckInQuote:
    """The account of the reservation with the extra person charge of the check-in on top. Nothing is written."""

    reservation_id: int
    rooms: tuple[CheckInRoomQuote, ...]
    lodging_total: Decimal
    charges_total: Decimal  # the charges already in the account, without the ones of this check-in
    paid_total: Decimal

    @property
    def out_of_service_room_codes(self) -> tuple[str, ...]:
        """Rooms that cannot be occupied: the check-in is refused (409 `room_out_of_service`) while any is left."""
        return tuple(room.room_code for room in self.rooms if room.is_out_of_service)

    @property
    def additional_charge_total(self) -> Decimal:
        return sum((room.additional_amount for room in self.rooms), ZERO)

    @property
    def total(self) -> Decimal:
        return self.lodging_total + self.charges_total + self.additional_charge_total

    @property
    def balance_due(self) -> Decimal:
        return self.total - self.paid_total


@dataclass(frozen=True, slots=True)
class QuoteCheckInCommand:
    reservation_id: int
    guests: Sequence[RoomGuests]


@dataclass(frozen=True, slots=True)
class CheckInCommand:
    hotel_id: int
    user_id: int
    reservation_id: int
    id_document_type: IdDocumentType
    id_document_number: str
    guests: Sequence[RoomGuests]
    arrived_at: datetime | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class CheckedIn:
    quote: CheckInQuote
    arrived_at: datetime
    occupied_room_ids: tuple[int, ...]
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class CheckInPlanner:
    """Prices the people of the check-in with the room types (HU-18, RF-24, RF-26).

    The nights already carry the extra people booked and earlier check-ins (a reservation rolled back
    and checked in again) left their own charge, so only people not covered yet are charged. Fewer
    people than booked change nothing in the account: nothing is refunded. A room that does not fit
    the maximum capacity is a 422 next to `guests`; a room missing from the request keeps its people.
    """

    def __init__(
        self,
        rooms: RoomRepository,
        room_types: RoomTypeRepository,
        check_ins: CheckInRepository,
    ) -> None:
        self._rooms = rooms
        self._room_types = room_types
        self._check_ins = check_ins

    async def plan(self, detail: ReservationDetail, guests: Sequence[RoomGuests]) -> CheckInQuote:
        active = _active_rooms(detail)
        requested = _guests_by_room(active, guests)
        billed = await self._check_ins.billed_additional_persons(detail.id)
        quotes = []
        for reservation_room in active:
            quotes.append(
                await self._quote_room(
                    reservation_room,
                    requested.get(reservation_room.id, reservation_room.guests_count),
                    billed.get(reservation_room.id, 0),
                )
            )
        account = detail.account
        return CheckInQuote(
            reservation_id=detail.id,
            rooms=tuple(quotes),
            lodging_total=account.lodging_total,
            charges_total=account.charges_total,
            paid_total=account.paid_total,
        )

    async def _quote_room(
        self, reservation_room: ReservationRoomDetail, guests: int, billed_by_charges: int
    ) -> CheckInRoomQuote:
        room = require_found("room", await self._rooms.get_by_id(reservation_room.room_id))
        room_type = require_found("room_type", await self._room_types.get_by_id(room.room_type.id))
        ensure_guests_fit(room_type, room.code, validated_guests(guests))
        billed_by_nights = max(
            (night.extra_persons for night in reservation_room.nights), default=0
        )
        return CheckInRoomQuote(
            reservation_room_id=reservation_room.id,
            room_id=room.id,
            room_code=room.code,
            room_type_name=room_type.name,
            guests=guests,
            booked_guests=reservation_room.guests_count,
            included_capacity=room_type.included_capacity,
            max_capacity=room_type.max_capacity,
            additional_persons=additional_persons(
                room_type, guests, billed_by_nights + billed_by_charges
            ),
            nights=len(reservation_room.nights),
            extra_person_price=room_type.extra_person_price,
            is_out_of_service=room.status is RoomStatus.OUT_OF_SERVICE,
        )


class QuoteCheckIn:
    """The check-in quote: people per room, the extra person charge, the new total, what is paid and what is left.

    Same rules as the check-in itself (409 `check_in_not_allowed`, 409 `check_in_too_early`, 422 on the
    people). Nothing is written. It also tells the payment how much more than the current balance the
    check-in will ask (`additional_charge_total`), so the guest can pay it before the charge exists.
    """

    def __init__(
        self,
        reader: ReservationReader,
        planner: CheckInPlanner,
        policies: HotelPoliciesRepository,
        clock: Clock,
    ) -> None:
        self._reader = reader
        self._planner = planner
        self._policies = policies
        self._clock = clock

    async def execute(self, command: QuoteCheckInCommand) -> CheckInQuote:
        detail = require_found("reservation", await self._reader.get_detail(command.reservation_id))
        today = await _hotel_today(self._policies, self._clock.now())
        ensure_can_check_in(detail.status, _check_in_date(detail), today)
        return await self._planner.plan(detail, command.guests)

    async def additional_charge_total(
        self, reservation_id: int, guests: Sequence[RoomGuests]
    ) -> Decimal:
        return (
            await self.execute(QuoteCheckInCommand(reservation_id, guests))
        ).additional_charge_total


class CheckInReservation:
    """Checks the guest in: identification, people, real arrival, extra person charge and balance covered (HU-18).

    In the transaction of the request, in this order:
    1. the identification is validated (422 next to `id_document_number`);
    2. the reservation is locked (`FOR UPDATE`, the lock a payment or a change takes) and read again,
       so a payment that is being charged finishes first;
    3. only «Confirmada» (409 `check_in_not_allowed`) and from the check-in day on the calendar of the
       hotel's time zone (409 `check_in_too_early`); the arrival is now by default, never future (422);
    4. the people are quoted (422 above the maximum capacity), a room «Fuera de servicio» refuses it
       (409 `room_out_of_service`; dirty or cleaning rooms are fine) and it is refused with
       409 `balance_due` unless what is paid covers the total with the extra person charge (RF-25);
    5. the charge, the people per room, the identification, `actual_check_in_at`, the status
       `in_house`, the rooms `occupied` and the history entry are saved together, and the audit log
       records `reservation_checked_in`.
    The events (`reservation.changed`, `room.status_changed`) are returned: the API publishes them in the same transaction.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        reader: ReservationReader,
        planner: CheckInPlanner,
        check_ins: CheckInRepository,
        policies: HotelPoliciesRepository,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._payments = payments
        self._reader = reader
        self._planner = planner
        self._check_ins = check_ins
        self._policies = policies
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: CheckInCommand) -> CheckedIn:
        id_document = IdDocument.validated(command.id_document_type, command.id_document_number)
        require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        detail = require_found("reservation", await self._reader.get_detail(command.reservation_id))
        now = self._clock.now()
        timezone = await _hotel_timezone(self._policies)
        check_in_date = _check_in_date(detail)
        ensure_can_check_in(detail.status, check_in_date, hotel_local_date(now, timezone))
        arrived_at = validated_arrival(command.arrived_at, now, timezone, check_in_date)

        quote = await self._planner.plan(detail, command.guests)
        if quote.out_of_service_room_codes:
            raise RoomOutOfServiceError(quote.out_of_service_room_codes)
        if quote.balance_due > 0:
            raise BalanceDueError(quote.balance_due)

        charge_type_id = await self._check_ins.additional_person_charge_type_id()
        charges = tuple(
            NewReservationCharge(
                reservation_id=detail.id,
                reservation_room_id=room.reservation_room_id,
                extra_charge_type_id=charge_type_id,
                description=f"Persona adicional, {room.nights} noche(s) en {room.room_code}",
                quantity=room.additional_persons,
                unit_amount=room.nights * room.extra_person_price,
                created_by=command.user_id,
            )
            for room in quote.rooms
            if room.additional_persons > 0
        )
        occupied_room_ids = await self._check_ins.check_in(
            CheckInRecord(
                reservation_id=detail.id,
                arrived_at=arrived_at,
                id_document=id_document,
                guests=tuple(
                    RoomGuests(room.reservation_room_id, room.guests) for room in quote.rooms
                ),
                charges=charges,
                changed_by=command.user_id,
                changed_at=now,
            )
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_checked_in",
                entity_type="reservation",
                entity_id=detail.id,
                old_values={
                    "status": ReservationStatus.CONFIRMED,
                    "guests": {room.room_code: room.booked_guests for room in quote.rooms},
                },
                new_values={
                    "status": ReservationStatus.IN_HOUSE,
                    "actual_check_in_at": arrived_at,
                    "id_document_type": id_document.type,
                    "guests": {room.room_code: room.guests for room in quote.rooms},
                    "additional_charge_total": quote.additional_charge_total,
                    "total": quote.total,
                    "paid_total": quote.paid_total,
                    "occupied_room_ids": list(occupied_room_ids),
                },
                ip_address=command.ip_address,
            )
        )
        events = (
            RealtimeEvent.reservation_changed(
                command.hotel_id, detail.id, ReservationStatus.IN_HOUSE
            ),
            *(
                RealtimeEvent.room_status_changed(command.hotel_id, room_id, RoomStatus.OCCUPIED)
                for room_id in occupied_room_ids
            ),
        )
        return CheckedIn(quote, arrived_at, occupied_room_ids, events)


def _active_rooms(detail: ReservationDetail) -> tuple[ReservationRoomDetail, ...]:
    return tuple(room for room in detail.rooms if room.released_at is None)


def _check_in_date(detail: ReservationDetail) -> date:
    return min(room.check_in_date for room in _active_rooms(detail))


def _guests_by_room(
    active: Sequence[ReservationRoomDetail], guests: Sequence[RoomGuests]
) -> dict[int, int]:
    known = {room.id for room in active}
    requested: dict[int, int] = {}
    for room_guests in guests:
        if room_guests.reservation_room_id not in known:
            raise FieldValidationError("rooms", ROOM_NOT_IN_RESERVATION_MESSAGE)
        if room_guests.reservation_room_id in requested:
            raise FieldValidationError("rooms", ROOM_REPEATED_MESSAGE)
        requested[room_guests.reservation_room_id] = room_guests.guests
    return requested


async def _hotel_timezone(policies: HotelPoliciesRepository) -> str:
    current = await policies.get()
    return current.values.timezone if current else DEFAULT_TIMEZONE


async def _hotel_today(policies: HotelPoliciesRepository, now: datetime) -> date:
    return hotel_local_date(now, await _hotel_timezone(policies))
