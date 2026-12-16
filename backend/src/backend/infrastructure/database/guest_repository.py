from collections.abc import Sequence

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.guests import Guest, GuestReservation, GuestValues
from backend.domain.ports import GuestRepository
from backend.infrastructure.database.models import (
    GuestModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
)

LIKE_ESCAPE = "\\"


def _contains_pattern(term: str) -> str:
    """`%term%` with the wildcards of the term itself escaped: a typed «%» or «_» is just a character."""
    escaped = (
        term.replace(LIKE_ESCAPE, LIKE_ESCAPE * 2)
        .replace("%", f"{LIKE_ESCAPE}%")
        .replace("_", f"{LIKE_ESCAPE}_")
    )
    return f"%{escaped}%"


def _to_guest(model: GuestModel) -> Guest:
    return Guest(
        id=model.id,
        full_name=model.full_name,
        phone=model.phone,
        email=model.email,
        origin=model.origin,
        notes=model.notes,
        created_at=model.created_at,
    )


class SqlAlchemyGuestRepository(GuestRepository):
    """Guests of the hotel in the transaction: row-level security filters, never a hand written WHERE.

    The search needs the `unaccent` extension (migration 0009): the terms arrive already without
    accents and in lower case (`search_terms`), the columns are unaccented by the database and
    compared with `ILIKE`.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search(self, terms: Sequence[str], limit: int) -> list[Guest]:
        query = select(GuestModel).order_by(func.lower(GuestModel.full_name), GuestModel.id)
        for term in terms:
            pattern = _contains_pattern(term)
            query = query.where(
                or_(
                    *(
                        func.unaccent(column).ilike(pattern, escape=LIKE_ESCAPE)
                        for column in (GuestModel.full_name, GuestModel.phone, GuestModel.email)
                    )
                )
            )
        rows = await self._session.scalars(query.limit(limit))
        return [_to_guest(model) for model in rows]

    async def get_by_id(self, guest_id: int) -> Guest | None:
        model = await self._session.scalar(select(GuestModel).where(GuestModel.id == guest_id))
        return None if model is None else _to_guest(model)

    async def add(self, values: GuestValues) -> Guest:
        model = GuestModel(
            full_name=values.full_name,
            phone=values.phone,
            email=values.email,
            origin=values.origin,
            notes=values.notes,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)  # `created_at` comes from the database
        return _to_guest(model)

    async def update(self, guest_id: int, values: GuestValues) -> Guest:
        await self._session.execute(
            update(GuestModel)
            .where(GuestModel.id == guest_id)
            .values(
                full_name=values.full_name,
                phone=values.phone,
                email=values.email,
                origin=values.origin,
                notes=values.notes,
            )
        )
        self._session.expire_all()  # `updated_at` is set by the database
        guest = await self.get_by_id(guest_id)
        if guest is None:  # the caller loaded it in this same transaction
            raise LookupError("The guest disappeared during its update")
        return guest

    async def list_reservations(self, guest_id: int) -> list[GuestReservation]:
        rows = await self._session.execute(
            select(
                ReservationModel.id,
                ReservationModel.folio,
                ReservationModel.status,
                ReservationModel.created_at,
                ReservationRoomModel.check_in_date,
                ReservationRoomModel.check_out_date,
                RoomModel.code,
            )
            .join(ReservationRoomModel, ReservationRoomModel.reservation_id == ReservationModel.id)
            .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
            .where(ReservationModel.guest_id == guest_id)
            .order_by(
                ReservationModel.created_at.desc(), ReservationModel.id.desc(), RoomModel.code
            )
        )
        history: dict[int, GuestReservation] = {}
        for row in rows:
            current = history.get(row.id)
            history[row.id] = GuestReservation(
                reservation_id=row.id,
                folio=row.folio,
                status=row.status,
                check_in=min(row.check_in_date, current.check_in) if current else row.check_in_date,
                check_out=(
                    max(row.check_out_date, current.check_out) if current else row.check_out_date
                ),
                room_codes=(*current.room_codes, row.code) if current else (row.code,),
                created_at=row.created_at,
            )
        return list(history.values())
