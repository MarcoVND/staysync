from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import CancellationType, ReservationStatus, RoomStatus
from backend.domain.errors import ConflictError, RoomNotAvailableError
from backend.domain.ports import ReservationRepository
from backend.domain.reservations import ExpiredHold, NewReservation, NewReservationRoom
from backend.infrastructure.database.models import (
    CleaningTaskModel,
    ReservationChargeModel,
    ReservationModel,
    ReservationRoomModel,
    ReservationRoomNightModel,
    ReservationStatusHistoryModel,
    RoomModel,
)

NO_OVERLAP_CONSTRAINT_NAME = "reservation_rooms_no_overlap"
STAY_HAS_LINKED_RECORDS_CODE = "stay_has_linked_records"
STAY_HAS_LINKED_RECORDS_MESSAGE = (
    "La estancia ya tiene cargos extra o tareas de limpieza ligados a sus habitaciones, "
    "por lo que no se puede reemplazar."
)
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
        await self._insert_rooms(reservation.id, new_reservation.rooms)
        return reservation.id

    async def replace_stay(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        await self._ensure_no_linked_records(reservation_id)
        # Delete, not release: `released_at` means «cancelled, no-show or expired», and the account
        # view and the detail would keep counting the dates of a released row. The audit log
        # (`reservation_modified`) keeps the previous stay. The nights go with their room (cascade).
        await self._session.execute(
            delete(ReservationRoomModel).where(
                ReservationRoomModel.reservation_id == reservation_id
            )
        )
        await self._session.flush()
        await self._insert_rooms(reservation_id, rooms)
        await self._session.execute(
            update(ReservationModel)
            .where(ReservationModel.id == reservation_id)
            .values(updated_at=func.now())
        )

    async def _ensure_no_linked_records(self, reservation_id: int) -> None:
        """Extra charges and cleaning tasks point to a `reservation_rooms` row with no cascade.

        Only reservations that have not started are changed (HU-15, HU-17), and those have neither;
        if one did, deleting the rooms would fail on the foreign key, so it is refused here with a
        409 instead of a 500.
        """
        room_ids = select(ReservationRoomModel.id).where(
            ReservationRoomModel.reservation_id == reservation_id
        )
        for linked in (ReservationChargeModel, CleaningTaskModel):
            found = await self._session.scalar(
                select(linked.id).where(linked.reservation_room_id.in_(room_ids)).limit(1)
            )
            if found is not None:
                raise ConflictError(STAY_HAS_LINKED_RECORDS_CODE, STAY_HAS_LINKED_RECORDS_MESSAGE)

    async def _insert_rooms(self, reservation_id: int, rooms: Sequence[NewReservationRoom]) -> None:
        for room in rooms:
            room_model = ReservationRoomModel(
                reservation_id=reservation_id,
                room_id=room.room_id,
                check_in_date=room.check_in,
                check_out_date=room.check_out,
                guests_count=room.guests,
            )
            self._session.add(room_model)
            await self._flush_or_translate_overlap(rooms)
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

    async def _flush_or_translate_overlap(self, rooms: Sequence[NewReservationRoom]) -> None:
        try:
            await self._session.flush()
        except IntegrityError as error:
            if NO_OVERLAP_CONSTRAINT_NAME in str(error.orig):
                raise RoomNotAvailableError([room.room_id for room in rooms]) from error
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
    ) -> tuple[int, ...]:
        values: dict[str, Any] = {"status": to_status}
        freed_room_ids: tuple[int, ...] = ()
        match to_status:
            case ReservationStatus.PENDING_DEPOSIT:
                values |= {"confirmed_at": None, "hold_expires_at": hold_expires_at}
            case ReservationStatus.CONFIRMED:
                values |= {"actual_check_in_at": None}
                freed_room_ids = await self._free_occupied_rooms(reservation_id)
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
        return freed_room_ids

    async def _free_occupied_rooms(self, reservation_id: int) -> tuple[int, ...]:
        """Back from «En estancia»: the rooms the check-in occupied are available again (never touches other statuses)."""
        room_ids = select(ReservationRoomModel.room_id).where(
            ReservationRoomModel.reservation_id == reservation_id,
            ReservationRoomModel.released_at.is_(None),
        )
        freed = await self._session.execute(
            update(RoomModel)
            .where(RoomModel.id.in_(room_ids), RoomModel.status == RoomStatus.OCCUPIED)
            .values(status=RoomStatus.AVAILABLE)
            .returning(RoomModel.id)
        )
        return tuple(sorted(freed.scalars()))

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
        released_room_ids = await self.close_reservation(
            hold.reservation_id,
            ReservationStatus.PENDING_DEPOSIT,
            ReservationStatus.CANCELLED,
            CancellationType.HOLD_EXPIRED,
            HOLD_EXPIRED_REASON,
            None,
            now,
        )
        return ExpiredHold(
            reservation_id=hold.reservation_id,
            folio=hold.folio,
            hold_expires_at=hold.hold_expires_at,
            released_room_ids=released_room_ids,
        )

    async def close_reservation(
        self,
        reservation_id: int,
        from_status: ReservationStatus,
        to_status: ReservationStatus,
        cancellation_type: CancellationType | None,
        reason: str | None,
        changed_by: int | None,
        changed_at: datetime,
    ) -> tuple[int, ...]:
        released_room_ids = (
            await self._session.scalars(
                update(ReservationRoomModel)
                .where(
                    ReservationRoomModel.reservation_id == reservation_id,
                    ReservationRoomModel.released_at.is_(None),
                )
                .values(released_at=changed_at)
                .returning(ReservationRoomModel.room_id)
            )
        ).all()
        values: dict[str, Any] = {"status": to_status}
        if to_status is ReservationStatus.CANCELLED:
            values |= {"cancellation_type": cancellation_type, "cancelled_at": changed_at}
        await self._session.execute(
            update(ReservationModel).where(ReservationModel.id == reservation_id).values(**values)
        )
        self._session.add(
            ReservationStatusHistoryModel(
                reservation_id=reservation_id,
                from_status=from_status,
                to_status=to_status,
                reason=reason,
                changed_by=changed_by,
                changed_at=changed_at,
            )
        )
        await self._session.flush()
        return tuple(sorted(released_room_ids))
