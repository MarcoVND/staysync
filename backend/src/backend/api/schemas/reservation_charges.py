from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from backend.application.reservations import AddReservationChargeCommand
from backend.domain.reservations import ReservationCharge


class AddReservationChargeRequest(BaseModel):
    """A catalog charge (`extra_charge_type_id`) or a free one («Otro»: description and amount).

    Shape only; the rules (quantity above 0, amount, description, room of the reservation) live in the domain.
    """

    extra_charge_type_id: int | None = None
    description: str | None = None
    reservation_room_id: int | None = None
    quantity: int = 1
    unit_amount: Decimal | None = None  # the suggested amount of the catalog charge when missing

    def to_command(
        self, hotel_id: int, user_id: int, reservation_id: int, ip_address: str | None
    ) -> AddReservationChargeCommand:
        return AddReservationChargeCommand(
            hotel_id=hotel_id,
            user_id=user_id,
            reservation_id=reservation_id,
            quantity=self.quantity,
            extra_charge_type_id=self.extra_charge_type_id,
            description=self.description,
            reservation_room_id=self.reservation_room_id,
            unit_amount=self.unit_amount,
            ip_address=ip_address,
        )


class ReservationChargeResponse(BaseModel):
    id: int
    extra_charge_type_id: int | None
    description: str
    reservation_room_id: int | None
    room_code: str | None
    quantity: int
    unit_amount: Decimal
    subtotal: Decimal
    created_by_id: int
    created_by_name: str
    created_at: datetime

    @classmethod
    def from_charge(cls, charge: ReservationCharge) -> ReservationChargeResponse:
        return cls(
            id=charge.id,
            extra_charge_type_id=charge.extra_charge_type_id,
            description=charge.description,
            reservation_room_id=charge.reservation_room_id,
            room_code=charge.room_code,
            quantity=charge.quantity,
            unit_amount=charge.unit_amount,
            subtotal=charge.subtotal,
            created_by_id=charge.created_by_id,
            created_by_name=charge.created_by_name,
            created_at=charge.created_at,
        )
