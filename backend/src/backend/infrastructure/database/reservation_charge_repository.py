from datetime import datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import ReservationChargeRepository
from backend.domain.reservations import NewReservationCharge, ReservationCharge
from backend.infrastructure.database.models import (
    ExtraChargeTypeModel,
    ReservationChargeModel,
    ReservationRoomModel,
    RoomModel,
    UserModel,
)


def charge_model(charge: NewReservationCharge, created_at: datetime) -> ReservationChargeModel:
    """The row of a charge; shared by the extra charges of a stay and the person charge of the check-in."""
    return ReservationChargeModel(
        reservation_id=charge.reservation_id,
        reservation_room_id=charge.reservation_room_id,
        extra_charge_type_id=charge.extra_charge_type_id,
        description=charge.description,
        quantity=charge.quantity,
        unit_amount=charge.unit_amount,
        created_by=charge.created_by,
        created_at=created_at,
    )


class SqlAlchemyReservationChargeRepository(ReservationChargeRepository):
    """Charges in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, charge: NewReservationCharge, created_at: datetime) -> int:
        model = charge_model(charge, created_at)
        self._session.add(model)
        await self._session.flush()
        return int(model.id)

    async def get(self, charge_id: int) -> ReservationCharge | None:
        rows = await self._rows(ReservationChargeModel.id == charge_id)
        return rows[0] if rows else None

    async def list_for_reservation(self, reservation_id: int) -> list[ReservationCharge]:
        return await self._rows(ReservationChargeModel.reservation_id == reservation_id)

    async def _rows(self, condition: ColumnElement[bool]) -> list[ReservationCharge]:
        result = await self._session.execute(
            select(
                ReservationChargeModel,
                ExtraChargeTypeModel.name.label("type_name"),
                RoomModel.code.label("room_code"),
                UserModel.full_name.label("author_name"),
            )
            .outerjoin(
                ExtraChargeTypeModel,
                ExtraChargeTypeModel.id == ReservationChargeModel.extra_charge_type_id,
            )
            .outerjoin(
                ReservationRoomModel,
                ReservationRoomModel.id == ReservationChargeModel.reservation_room_id,
            )
            .outerjoin(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
            .join(UserModel, UserModel.id == ReservationChargeModel.created_by)
            .where(condition)
            .order_by(ReservationChargeModel.created_at, ReservationChargeModel.id)
        )
        return [
            ReservationCharge(
                id=row.ReservationChargeModel.id,
                reservation_id=row.ReservationChargeModel.reservation_id,
                extra_charge_type_id=row.ReservationChargeModel.extra_charge_type_id,
                description=row.ReservationChargeModel.description or row.type_name,
                reservation_room_id=row.ReservationChargeModel.reservation_room_id,
                room_code=row.room_code,
                quantity=row.ReservationChargeModel.quantity,
                unit_amount=row.ReservationChargeModel.unit_amount,
                created_by_id=row.ReservationChargeModel.created_by,
                created_by_name=row.author_name,
                created_at=row.ReservationChargeModel.created_at,
            )
            for row in result
        ]
