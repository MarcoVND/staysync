"""Extra charges of a stay (HU-19, RF-27): the receptionist adds them while the guest is in the hotel.

A charge is picked from the catalog (the suggested amount is only a suggestion, the receptionist can
adjust it) or captured by hand with its description and amount. It may belong to one room of the
reservation. All charges are paid in full at the check-out, so they live in the account of the stay.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError, FieldValidationError
from backend.domain.extra_charges import ExtraCharge
from backend.domain.reservations.status import (
    RESERVATION_STATUS_LABELS,
    ReservationAction,
    allowed_actions,
)
from backend.domain.room_types import MAX_MONEY, MONEY_STEP

MAX_CHARGE_DESCRIPTION_LENGTH = 255  # column `reservation_charges.description`
MAX_CHARGE_QUANTITY = 32767  # column `reservation_charges.quantity` (smallint)
DESCRIPTION_REQUIRED_MESSAGE = "Captura la descripción del cargo"
DESCRIPTION_TOO_LONG_MESSAGE = (
    f"La descripción admite máximo {MAX_CHARGE_DESCRIPTION_LENGTH} caracteres"
)
QUANTITY_POSITIVE_MESSAGE = "La cantidad debe ser mayor que 0"
QUANTITY_TOO_LARGE_MESSAGE = f"La cantidad admite máximo {MAX_CHARGE_QUANTITY}"
AMOUNT_REQUIRED_MESSAGE = "Captura el monto del cargo"
AMOUNT_NEGATIVE_MESSAGE = "El monto no puede ser negativo"
AMOUNT_DECIMALS_MESSAGE = "Usa máximo 2 decimales"
AMOUNT_TOO_LARGE_MESSAGE = "El monto es demasiado grande"
CHARGE_TYPE_INACTIVE_MESSAGE = "El cargo seleccionado ya no está disponible"
ROOM_NOT_IN_RESERVATION_MESSAGE = "La habitación no pertenece a la reservación"


class ReservationChargeNotAllowedError(ConflictError):
    """Charges are only added while the guest is «En estancia»: the API answers 409."""

    CODE = "charge_not_allowed"

    def __init__(self, status: ReservationStatus) -> None:
        super().__init__(
            self.CODE,
            f"No se pueden agregar cargos a una reservación «{RESERVATION_STATUS_LABELS[status]}»: "
            "solo en estancia",
            {"status": status.value},
        )


@dataclass(frozen=True, slots=True)
class NewReservationCharge:
    """A charge to add to the account of the reservation, for one room or the whole stay."""

    reservation_id: int
    reservation_room_id: int | None
    extra_charge_type_id: int | None
    description: str | None
    quantity: int
    unit_amount: Decimal
    created_by: int


@dataclass(frozen=True, slots=True)
class ReservationCharge:
    """A charge of the account as the statement shows it, with the description resolved."""

    id: int
    reservation_id: int
    extra_charge_type_id: int | None
    description: str
    reservation_room_id: int | None
    room_code: str | None
    quantity: int
    unit_amount: Decimal
    created_by_id: int
    created_by_name: str
    created_at: datetime

    @property
    def subtotal(self) -> Decimal:
        return self.quantity * self.unit_amount


def ensure_can_add_charge(status: ReservationStatus) -> None:
    if ReservationAction.ADD_CHARGE not in allowed_actions(status):
        raise ReservationChargeNotAllowedError(status)


def validated_new_charge(
    *,
    reservation_id: int,
    created_by: int,
    charge_type: ExtraCharge | None,
    description: str | None,
    reservation_room_id: int | None,
    reservation_room_ids: Collection[int],
    quantity: int,
    unit_amount: Decimal | None,
) -> NewReservationCharge:
    """The charge ready to store; errors (422) name the field they belong to.

    - a catalog charge must be active and its amount defaults to the suggested one;
    - «Otro» (no catalog charge) needs a description and an amount;
    - the quantity is above 0, the amount is not negative and has at most 2 decimals;
    - the room, when given, is one of the active rooms of this reservation.
    """
    if charge_type is not None and not charge_type.is_active:
        raise FieldValidationError("extra_charge_type_id", CHARGE_TYPE_INACTIVE_MESSAGE)
    cleaned_description = _validated_description(description, required=charge_type is None)
    if reservation_room_id is not None and reservation_room_id not in reservation_room_ids:
        raise FieldValidationError("reservation_room_id", ROOM_NOT_IN_RESERVATION_MESSAGE)
    if quantity <= 0:
        raise FieldValidationError("quantity", QUANTITY_POSITIVE_MESSAGE)
    if quantity > MAX_CHARGE_QUANTITY:
        raise FieldValidationError("quantity", QUANTITY_TOO_LARGE_MESSAGE)
    if unit_amount is None:
        if charge_type is None:
            raise FieldValidationError("unit_amount", AMOUNT_REQUIRED_MESSAGE)
        unit_amount = charge_type.suggested_amount
    return NewReservationCharge(
        reservation_id=reservation_id,
        reservation_room_id=reservation_room_id,
        extra_charge_type_id=charge_type.id if charge_type else None,
        description=cleaned_description,
        quantity=quantity,
        unit_amount=_validated_unit_amount(unit_amount),
        created_by=created_by,
    )


def _validated_description(description: str | None, *, required: bool) -> str | None:
    cleaned = (description or "").strip()
    if not cleaned:
        if required:
            raise FieldValidationError("description", DESCRIPTION_REQUIRED_MESSAGE)
        return None
    if len(cleaned) > MAX_CHARGE_DESCRIPTION_LENGTH:
        raise FieldValidationError("description", DESCRIPTION_TOO_LONG_MESSAGE)
    return cleaned


def _validated_unit_amount(amount: Decimal) -> Decimal:
    if not amount.is_finite():
        raise FieldValidationError("unit_amount", AMOUNT_DECIMALS_MESSAGE)
    if amount < 0:
        raise FieldValidationError("unit_amount", AMOUNT_NEGATIVE_MESSAGE)
    cents = amount.quantize(MONEY_STEP)
    if cents != amount:
        raise FieldValidationError("unit_amount", AMOUNT_DECIMALS_MESSAGE)
    if cents > MAX_MONEY:
        raise FieldValidationError("unit_amount", AMOUNT_TOO_LARGE_MESSAGE)
    return cents
