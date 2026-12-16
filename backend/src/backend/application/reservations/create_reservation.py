from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from backend.application.guests import GuestFieldRules, register_guest
from backend.application.reservations.reservation_plan import (
    ReservationPlan,
    ReservationPlanner,
    RoomRequest,
)
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.availability import StayRange
from backend.domain.enums import ReservationSource, ReservationStatus
from backend.domain.errors import FieldValidationError, InvalidReferenceError
from backend.domain.guests import Guest, GuestValues
from backend.domain.ports import (
    AuditLog,
    DocumentNumberGenerator,
    GuestRepository,
    ReservationRepository,
    RoomBookingRepository,
)
from backend.domain.reservations import (
    NewReservation,
    NewReservationNight,
    NewReservationRoom,
)

GUEST_REQUIRED_MESSAGE = "Elige un huésped registrado o captura uno nuevo"
GUEST_AMBIGUOUS_MESSAGE = "Indica un huésped registrado o uno nuevo, no ambos"


@dataclass(frozen=True, slots=True)
class CreateReservationCommand:
    """The stay and the people, the guest (an existing one or the data of a new one) and the channel."""

    hotel_id: int
    user_id: int
    stay: StayRange
    rooms: Sequence[RoomRequest]
    source: ReservationSource
    guest_id: int | None = None
    new_guest: GuestValues | None = None
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class CreatedReservation:
    id: int
    folio: str
    status: ReservationStatus
    source: ReservationSource
    guest: Guest
    plan: ReservationPlan

    @property
    def deposit_required(self) -> Decimal:
        return self.plan.deposit_required


class CreateReservation:
    """Creates a reservation in `pending_deposit` without overselling a room (HU-13, RF-14 to RF-17).

    Everything happens in the transaction of the request, in this order:
    1. validate and price (capacity, dates, policies) and validate the guest, with no lock;
    2. lock the rooms (`FOR UPDATE`, in id order), so a concurrent reservation of the same rooms waits;
    3. read the bookings again and refuse (409 `room_not_available`) if a room is no longer free;
    4. register the guest if it is new, take the folio of the hotel (TEC-11) and save the reservation
       with its frozen nights, the deposit percentage of today and the hold expiration.
    The exclusion constraint of the database is the last defense: its violation is the same 409.
    Any error rolls everything back, including a new guest and the folio taken.
    """

    def __init__(
        self,
        planner: ReservationPlanner,
        guests: GuestRepository,
        bookings: RoomBookingRepository,
        reservations: ReservationRepository,
        numbers: DocumentNumberGenerator,
        audit_log: AuditLog,
    ) -> None:
        self._planner = planner
        self._guests = guests
        self._bookings = bookings
        self._reservations = reservations
        self._numbers = numbers
        self._audit_log = audit_log

    async def execute(self, command: CreateReservationCommand) -> CreatedReservation:
        actor = AuditActor.hotel_user(command.user_id)
        plan = await self._planner.plan(command.stay, command.rooms)
        guest_or_values = await self._resolve_guest(command)

        await self._bookings.lock_rooms(plan.room_ids)
        await self._planner.ensure_rooms_are_free(plan)

        guest = (
            guest_or_values
            if isinstance(guest_or_values, Guest)
            else await register_guest(
                self._guests, self._audit_log, guest_or_values, actor, command.ip_address
            )
        )
        folio = await self._numbers.next_reservation_folio(command.hotel_id)
        reservation_id = await self._reservations.add(
            self._new_reservation(command, plan, guest.id, folio)
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="reservation_created",
                entity_type="reservation",
                entity_id=reservation_id,
                new_values={
                    "folio": folio,
                    "guest_id": guest.id,
                    "source": command.source,
                    "rooms": [planned.room.code for planned in plan.rooms],
                    "check_in": plan.stay.check_in.isoformat(),
                    "check_out": plan.stay.check_out.isoformat(),
                    "total": plan.total,
                    "deposit_percentage": plan.deposit_percentage,
                },
                ip_address=command.ip_address,
            )
        )
        return CreatedReservation(
            id=reservation_id,
            folio=folio,
            status=ReservationStatus.PENDING_DEPOSIT,
            source=command.source,
            guest=guest,
            plan=plan,
        )

    async def _resolve_guest(self, command: CreateReservationCommand) -> Guest | GuestValues:
        """The registered guest, or the validated data of the new one (saved only once the rooms are locked)."""
        if command.guest_id is not None and command.new_guest is not None:
            raise FieldValidationError("guest", GUEST_AMBIGUOUS_MESSAGE)
        if command.guest_id is not None:
            guest = await self._guests.get_by_id(command.guest_id)
            if guest is None:
                raise InvalidReferenceError("guest_id")
            return guest
        if command.new_guest is None:
            raise FieldValidationError("guest", GUEST_REQUIRED_MESSAGE)
        return GuestFieldRules.normalized(command.new_guest)

    @staticmethod
    def _new_reservation(
        command: CreateReservationCommand, plan: ReservationPlan, guest_id: int, folio: str
    ) -> NewReservation:
        return NewReservation(
            folio=folio,
            guest_id=guest_id,
            source=command.source,
            deposit_percentage=plan.deposit_percentage,
            hold_expires_at=plan.hold_expires_at,
            created_by=command.user_id,
            rooms=tuple(
                NewReservationRoom(
                    room_id=planned.room.id,
                    check_in=plan.stay.check_in,
                    check_out=plan.stay.check_out,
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
                for planned in plan.rooms
            ),
        )
