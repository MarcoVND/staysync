from dataclasses import dataclass
from decimal import Decimal

from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.ports import (
    AuditLog,
    Clock,
    ExtraChargeRepository,
    PaymentRepository,
    ReservationChargeRepository,
    ReservationReader,
)
from backend.domain.realtime import RealtimeEvent
from backend.domain.reservations import (
    ReservationCharge,
    ensure_can_add_charge,
    validated_new_charge,
)


@dataclass(frozen=True, slots=True)
class AddReservationChargeCommand:
    hotel_id: int
    user_id: int
    reservation_id: int
    quantity: int
    extra_charge_type_id: int | None = None  # None is «Otro»: the description is required
    description: str | None = None
    reservation_room_id: int | None = None
    unit_amount: Decimal | None = None  # the suggested amount of the catalog charge when missing
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class AddedReservationCharge:
    charge: ReservationCharge
    events: tuple[RealtimeEvent, ...]  # queued in the transaction: delivered on commit


class AddReservationCharge:
    """Adds an extra charge to the account of a stay «En estancia» (HU-19).

    In the transaction of the request, in this order:
    1. the reservation is locked (`FOR UPDATE`, like a payment or the check-in), so the balance
       the next payment sees already includes the charge;
    2. only «En estancia» accepts charges (409 `charge_not_allowed`);
    3. the catalog charge (404 if unknown, 422 if inactive), the room of this reservation, the
       quantity, the amount and the description are validated (422 next to the field);
    4. the charge is saved with the clock time and the audit log records `reservation_charge_added`.
    """

    def __init__(
        self,
        payments: PaymentRepository,
        reader: ReservationReader,
        catalog: ExtraChargeRepository,
        charges: ReservationChargeRepository,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._payments = payments
        self._reader = reader
        self._catalog = catalog
        self._charges = charges
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: AddReservationChargeCommand) -> AddedReservationCharge:
        account = require_found(
            "reservation", await self._payments.lock_reservation_account(command.reservation_id)
        )
        ensure_can_add_charge(account.status)
        detail = require_found("reservation", await self._reader.get_detail(command.reservation_id))
        charge_type = (
            require_found(
                "extra_charge", await self._catalog.get_by_id(command.extra_charge_type_id)
            )
            if command.extra_charge_type_id is not None
            else None
        )
        new_charge = validated_new_charge(
            reservation_id=account.reservation_id,
            created_by=command.user_id,
            charge_type=charge_type,
            description=command.description,
            reservation_room_id=command.reservation_room_id,
            reservation_room_ids={room.id for room in detail.rooms if room.released_at is None},
            quantity=command.quantity,
            unit_amount=command.unit_amount,
        )
        charge_id = await self._charges.add(new_charge, self._clock.now())
        charge = require_found("reservation_charge", await self._charges.get(charge_id))
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(command.user_id),
                action="reservation_charge_added",
                entity_type="reservation_charge",
                entity_id=charge.id,
                new_values={
                    "reservation_id": charge.reservation_id,
                    "extra_charge_type_id": charge.extra_charge_type_id,
                    "description": charge.description,
                    "room_code": charge.room_code,
                    "quantity": charge.quantity,
                    "unit_amount": charge.unit_amount,
                    "subtotal": charge.subtotal,
                },
                ip_address=command.ip_address,
            )
        )
        event = RealtimeEvent.reservation_changed(
            command.hotel_id, account.reservation_id, account.status
        )
        return AddedReservationCharge(charge, (event,))


class ListReservationCharges:
    """The charges of the account of a stay, the oldest first; 404 if the reservation does not exist."""

    def __init__(self, reader: ReservationReader, charges: ReservationChargeRepository) -> None:
        self._reader = reader
        self._charges = charges

    async def execute(self, reservation_id: int) -> list[ReservationCharge]:
        require_found("reservation", await self._reader.get_detail(reservation_id))
        return await self._charges.list_for_reservation(reservation_id)
