from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.enums import ReservationStatus, RoomStatus
from backend.domain.panel import PANEL_SECTION_LIMIT, PanelReservation
from backend.domain.ports import DailyPanelReader
from backend.infrastructure.database.models import (
    GuestModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
)
from backend.infrastructure.database.reservation_reader import ACCOUNT

STATUS = ReservationStatus


class SqlAlchemyDailyPanelReader(DailyPanelReader):
    """The home screen of the hotel in the transaction of the request; row-level security does the filtering.

    Every list is two queries (the reservations and, for all of them at once, their rooms).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def arrivals_on(self, day: date, location_id: int | None) -> Sequence[PanelReservation]:
        return await self._reservations(
            [
                ReservationModel.status.in_((STATUS.CONFIRMED, STATUS.PENDING_DEPOSIT)),
                ACCOUNT.c.check_in_date == day,
            ],
            location_id,
            order_by=(ReservationModel.folio,),
        )

    async def departures_on(self, day: date, location_id: int | None) -> Sequence[PanelReservation]:
        return await self._reservations(
            [ReservationModel.status == STATUS.IN_HOUSE, ACCOUNT.c.check_out_date == day],
            location_id,
            order_by=(ReservationModel.folio,),
        )

    async def overdue_arrivals_before(
        self, day: date, location_id: int | None
    ) -> Sequence[PanelReservation]:
        return await self._reservations(
            [ReservationModel.status == STATUS.CONFIRMED, ACCOUNT.c.check_in_date < day],
            location_id,
            order_by=(ACCOUNT.c.check_in_date, ReservationModel.folio),
        )

    async def holds_ending_before(
        self, deadline: datetime, location_id: int | None
    ) -> Sequence[PanelReservation]:
        return await self._reservations(
            [
                ReservationModel.status == STATUS.PENDING_DEPOSIT,
                ReservationModel.hold_expires_at.is_not(None),
                ReservationModel.hold_expires_at < deadline,
            ],
            location_id,
            order_by=(ReservationModel.hold_expires_at, ReservationModel.folio),
        )

    async def count_rooms_by_status(self, location_id: int | None) -> dict[RoomStatus, int]:
        query = (
            select(RoomModel.status, func.count())
            .where(RoomModel.is_active.is_(True))
            .group_by(RoomModel.status)
        )
        if location_id is not None:
            query = query.where(RoomModel.location_id == location_id)
        return {status: count for status, count in await self._session.execute(query)}

    async def _reservations(
        self,
        conditions: list[ColumnElement[bool]],
        location_id: int | None,
        *,
        order_by: tuple[Any, ...],
    ) -> list[PanelReservation]:
        query = (
            select(
                ReservationModel.id,
                ReservationModel.folio,
                ReservationModel.status,
                ReservationModel.hold_expires_at,
                GuestModel.full_name.label("guest_name"),
                ACCOUNT.c.check_in_date,
                ACCOUNT.c.check_out_date,
                ACCOUNT.c.balance_due,
            )
            .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
            .join(ACCOUNT, ACCOUNT.c.reservation_id == ReservationModel.id)
            .where(*conditions)
            .order_by(*order_by, ReservationModel.id)
            .limit(PANEL_SECTION_LIMIT)
        )
        if location_id is not None:
            query = query.where(
                select(ReservationRoomModel.id)
                .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
                .where(
                    ReservationRoomModel.reservation_id == ReservationModel.id,
                    ReservationRoomModel.released_at.is_(None),
                    RoomModel.location_id == location_id,
                )
                .exists()
            )
        rows = (await self._session.execute(query)).all()
        rooms = await self._rooms_of([row.id for row in rows])
        return [
            PanelReservation(
                id=row.id,
                folio=row.folio,
                status=row.status,
                guest_name=row.guest_name,
                room_codes=tuple(code for code, _ in rooms[row.id]),
                guests_count=sum(guests for _, guests in rooms[row.id]),
                check_in_date=row.check_in_date,
                check_out_date=row.check_out_date,
                balance_due=row.balance_due,
                hold_expires_at=row.hold_expires_at,
            )
            for row in rows
        ]

    async def _rooms_of(self, reservation_ids: list[int]) -> dict[int, list[tuple[str, int]]]:
        """The codes and people of the rooms each reservation still holds."""
        rooms: dict[int, list[tuple[str, int]]] = defaultdict(list)
        if not reservation_ids:
            return rooms
        rows = await self._session.execute(
            select(
                ReservationRoomModel.reservation_id,
                RoomModel.code,
                ReservationRoomModel.guests_count,
            )
            .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
            .where(
                ReservationRoomModel.reservation_id.in_(reservation_ids),
                ReservationRoomModel.released_at.is_(None),
            )
            .order_by(ReservationRoomModel.check_in_date, ReservationRoomModel.id)
        )
        for row in rows:
            rooms[row.reservation_id].append((row.code, row.guests_count))
        return rooms


__all__ = ["SqlAlchemyDailyPanelReader"]
