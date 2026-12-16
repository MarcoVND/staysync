from collections.abc import Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.availability import RoomBooking
from backend.domain.ports import RoomBookingRepository
from backend.infrastructure.database.models import (
    GuestModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
)


class SqlAlchemyRoomBookingRepository(RoomBookingRepository):
    """Room bookings of the hotel in the transaction: row-level security filters, never a hand written WHERE.

    One query joins the reservation and the guest, so the calendar never asks per room.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_holding(self, check_in: date, check_out: date) -> list[RoomBooking]:
        rows = await self._session.execute(
            select(
                ReservationRoomModel.room_id,
                ReservationRoomModel.reservation_id,
                ReservationRoomModel.check_in_date,
                ReservationRoomModel.check_out_date,
                ReservationModel.folio,
                ReservationModel.status,
                GuestModel.full_name,
            )
            .join(ReservationModel, ReservationModel.id == ReservationRoomModel.reservation_id)
            .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
            .where(
                ReservationRoomModel.released_at.is_(None),
                ReservationRoomModel.check_in_date < check_out,
                ReservationRoomModel.check_out_date > check_in,
            )
            .order_by(
                ReservationRoomModel.room_id,
                ReservationRoomModel.check_in_date,
                ReservationRoomModel.id,
            )
        )
        return [
            RoomBooking(
                room_id=row.room_id,
                reservation_id=row.reservation_id,
                folio=row.folio,
                status=row.status,
                guest_name=row.full_name,
                check_in=row.check_in_date,
                check_out=row.check_out_date,
            )
            for row in rows
        ]

    async def lock_rooms(self, room_ids: Sequence[int]) -> None:
        # Ordered by id: two reservations of overlapping room sets lock them in the same order.
        await self._session.execute(
            select(RoomModel.id)
            .where(RoomModel.id.in_(room_ids))
            .order_by(RoomModel.id)
            .with_for_update()
        )
