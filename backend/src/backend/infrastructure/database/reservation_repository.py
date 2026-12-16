from datetime import datetime

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import ReservationStatus
from backend.domain.errors import RoomNotAvailableError
from backend.domain.ports import ReservationRepository
from backend.domain.reservations import NewReservation
from backend.infrastructure.database.models import (
    ReservationModel,
    ReservationRoomModel,
    ReservationRoomNightModel,
    ReservationStatusHistoryModel,
)

NO_OVERLAP_CONSTRAINT_NAME = "reservation_rooms_no_overlap"


class SqlAlchemyReservationRepository(ReservationRepository):
    """Saves reservations in the transaction of the request: `hotel_id` comes from the tenant scope."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, new_reservation: NewReservation) -> int:
        reservation = ReservationModel(
            folio=new_reservation.folio,
            guest_id=new_reservation.guest_id,
            status=ReservationStatus.PENDING_DEPOSIT,
            source=new_reservation.source,
            deposit_percentage=new_reservation.deposit_percentage,
            hold_expires_at=new_reservation.hold_expires_at,
            created_by=new_reservation.created_by,
        )
        self._session.add(reservation)
        await self._session.flush()
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=reservation.id,
                from_status=None,
                to_status=ReservationStatus.PENDING_DEPOSIT,
                changed_by=new_reservation.created_by,
            )
        )
        for room in new_reservation.rooms:
            room_model = ReservationRoomModel(
                reservation_id=reservation.id,
                room_id=room.room_id,
                check_in_date=room.check_in,
                check_out_date=room.check_out,
                guests_count=room.guests,
            )
            self._session.add(room_model)
            await self._flush_or_translate_overlap(new_reservation)
            self._session.add_all(
                ReservationRoomNightModel(
                    reservation_room_id=room_model.id,
                    night_date=night.night,
                    season_id=night.season_id,
                    room_rate=night.room_rate,
                    extra_persons=night.extra_persons,
                    extra_person_rate=night.extra_person_rate,
                )
                for night in room.nights
            )
        await self._session.flush()
        return reservation.id

    async def _flush_or_translate_overlap(self, new_reservation: NewReservation) -> None:
        try:
            await self._session.flush()
        except IntegrityError as error:
            if NO_OVERLAP_CONSTRAINT_NAME in str(error.orig):
                raise RoomNotAvailableError(
                    [room.room_id for room in new_reservation.rooms]
                ) from error
            raise

    async def confirm(self, reservation_id: int, confirmed_at: datetime, changed_by: int) -> None:
        await self._session.execute(
            update(ReservationModel)
            .where(ReservationModel.id == reservation_id)
            .values(
                status=ReservationStatus.CONFIRMED, confirmed_at=confirmed_at, hold_expires_at=None
            )
        )
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=reservation_id,
                from_status=ReservationStatus.PENDING_DEPOSIT,
                to_status=ReservationStatus.CONFIRMED,
                changed_by=changed_by,
                changed_at=confirmed_at,
            )
        )
        await self._session.flush()
