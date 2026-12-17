from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.extra_charges import ADDITIONAL_PERSON_SYSTEM_CODE
from backend.domain.ports import CheckInRepository
from backend.domain.reservations import CheckInRecord
from backend.infrastructure.database.models import (
    ExtraChargeTypeModel,
    ReservationChargeModel,
    ReservationModel,
    ReservationRoomModel,
    ReservationStatusHistoryModel,
    RoomModel,
)


class SqlAlchemyCheckInRepository(CheckInRepository):
    """The check-in in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def billed_additional_persons(self, reservation_id: int) -> dict[int, int]:
        rows = await self._session.execute(
            select(
                ReservationChargeModel.reservation_room_id,
                func.sum(ReservationChargeModel.quantity),
            )
            .join(
                ExtraChargeTypeModel,
                ExtraChargeTypeModel.id == ReservationChargeModel.extra_charge_type_id,
            )
            .where(
                ReservationChargeModel.reservation_id == reservation_id,
                ReservationChargeModel.reservation_room_id.is_not(None),
                ExtraChargeTypeModel.system_code == ADDITIONAL_PERSON_SYSTEM_CODE,
            )
            .group_by(ReservationChargeModel.reservation_room_id)
        )
        return {room_id: int(persons) for room_id, persons in rows}

    async def additional_person_charge_type_id(self) -> int | None:
        charge_type_id: int | None = await self._session.scalar(
            select(ExtraChargeTypeModel.id).where(
                ExtraChargeTypeModel.system_code == ADDITIONAL_PERSON_SYSTEM_CODE
            )
        )
        return charge_type_id

    async def check_in(self, record: CheckInRecord) -> tuple[int, ...]:
        self._session.add_all(
            ReservationChargeModel(
                reservation_id=charge.reservation_id,
                reservation_room_id=charge.reservation_room_id,
                extra_charge_type_id=charge.extra_charge_type_id,
                description=charge.description,
                quantity=charge.quantity,
                unit_amount=charge.unit_amount,
                created_by=charge.created_by,
                created_at=record.changed_at,
            )
            for charge in record.charges
        )
        for room_guests in record.guests:
            await self._session.execute(
                update(ReservationRoomModel)
                .where(ReservationRoomModel.id == room_guests.reservation_room_id)
                .values(guests_count=room_guests.guests)
            )
        await self._session.execute(
            update(ReservationModel)
            .where(ReservationModel.id == record.reservation_id)
            .values(
                status=ReservationStatus.IN_HOUSE,
                actual_check_in_at=record.arrived_at,
                id_document_type=record.id_document.type,
                id_document_number=record.id_document.number,
            )
        )
        room_ids = (
            await self._session.scalars(
                select(ReservationRoomModel.room_id).where(
                    ReservationRoomModel.reservation_id == record.reservation_id,
                    ReservationRoomModel.released_at.is_(None),
                )
            )
        ).all()
        await self._session.execute(
            update(RoomModel).where(RoomModel.id.in_(room_ids)).values(status=RoomStatus.OCCUPIED)
        )
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=record.reservation_id,
                from_status=ReservationStatus.CONFIRMED,
                to_status=ReservationStatus.IN_HOUSE,
                changed_by=record.changed_by,
                changed_at=record.changed_at,
            )
        )
        await self._session.flush()
        return tuple(sorted(room_ids))
