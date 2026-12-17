from datetime import datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import CancellationType, ReservationStatus
from backend.domain.errors import RoomNotAvailableError
from backend.domain.ports import ReservationRepository
from backend.domain.reservations import ExpiredHold, NewReservation
from backend.infrastructure.database.models import (
    ReservationModel,
    ReservationRoomModel,
    ReservationRoomNightModel,
    ReservationStatusHistoryModel,
)

NO_OVERLAP_CONSTRAINT_NAME = "reservation_rooms_no_overlap"
HOLD_EXPIRED_REASON = "Venció el apartado sin anticipo"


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

    async def rollback_status(
        self,
        reservation_id: int,
        from_status: ReservationStatus,
        to_status: ReservationStatus,
        reason: str,
        changed_by: int,
        changed_at: datetime,
        hold_expires_at: datetime | None,
    ) -> None:
        values: dict[str, Any] = {"status": to_status}
        match to_status:
            case ReservationStatus.PENDING_DEPOSIT:
                values |= {"confirmed_at": None, "hold_expires_at": hold_expires_at}
            case ReservationStatus.CONFIRMED:
                values |= {"actual_check_in_at": None}
            case ReservationStatus.IN_HOUSE:
                values |= {"actual_check_out_at": None}
        await self._session.execute(
            update(ReservationModel).where(ReservationModel.id == reservation_id).values(**values)
        )
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=reservation_id,
                from_status=from_status,
                to_status=to_status,
                is_rollback=True,
                reason=reason,
                changed_by=changed_by,
                changed_at=changed_at,
            )
        )
        await self._session.flush()

    async def claim_expired_holds(self, now: datetime) -> list[ExpiredHold]:
        rows = await self._session.execute(
            select(ReservationModel.id, ReservationModel.folio, ReservationModel.hold_expires_at)
            .where(
                ReservationModel.status == ReservationStatus.PENDING_DEPOSIT,
                ReservationModel.hold_expires_at <= now,
            )
            .order_by(ReservationModel.id)
            .with_for_update(skip_locked=True)
        )
        return [
            ExpiredHold(reservation_id=row.id, folio=row.folio, hold_expires_at=row.hold_expires_at)
            for row in rows
        ]

    async def cancel_expired_hold(self, hold: ExpiredHold, now: datetime) -> ExpiredHold:
        released_room_ids = tuple(
            (
                await self._session.scalars(
                    update(ReservationRoomModel)
                    .where(
                        ReservationRoomModel.reservation_id == hold.reservation_id,
                        ReservationRoomModel.released_at.is_(None),
                    )
                    .values(released_at=now)
                    .returning(ReservationRoomModel.room_id)
                )
            ).all()
        )
        await self._session.execute(
            update(ReservationModel)
            .where(ReservationModel.id == hold.reservation_id)
            .values(
                status=ReservationStatus.CANCELLED,
                cancellation_type=CancellationType.HOLD_EXPIRED,
                cancelled_at=now,
            )
        )
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=hold.reservation_id,
                from_status=ReservationStatus.PENDING_DEPOSIT,
                to_status=ReservationStatus.CANCELLED,
                reason=HOLD_EXPIRED_REASON,
                changed_by=None,
                changed_at=now,
            )
        )
        await self._session.flush()
        return ExpiredHold(
            reservation_id=hold.reservation_id,
            folio=hold.folio,
            hold_expires_at=hold.hold_expires_at,
            released_room_ids=tuple(sorted(released_room_ids)),
        )
