from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.emails import EmailLogEntry
from backend.domain.ports import EmailLogReader, ReservationEmailContextReader
from backend.domain.reservations import ReservationEmailContext, ReservationEmailStay
from backend.infrastructure.database.models import (
    EmailNotificationModel,
    GuestModel,
    LocationModel,
    ReservationModel,
    ReservationRoomModel,
    RoomModel,
    RoomTypeModel,
)

_ACCOUNT_QUERY = text(
    "SELECT lodging_total + charges_total AS total, paid_total, balance_due "
    "FROM v_reservation_account WHERE reservation_id = :reservation_id"
)


class SqlAlchemyReservationEmailContextReader(ReservationEmailContextReader):
    """Reads in the transaction of the request: row-level security scopes every query to the hotel."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, reservation_id: int) -> ReservationEmailContext | None:
        guest = (
            await self._session.execute(
                select(ReservationModel.folio, GuestModel.full_name, GuestModel.email)
                .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
                .where(ReservationModel.id == reservation_id)
            )
        ).one_or_none()
        if guest is None:
            return None
        stays = await self._session.execute(
            select(
                RoomModel.code,
                RoomTypeModel.name.label("room_type_name"),
                LocationModel.name.label("location_name"),
                ReservationRoomModel.check_in_date,
                ReservationRoomModel.check_out_date,
            )
            .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
            .join(RoomTypeModel, RoomTypeModel.id == RoomModel.room_type_id)
            .join(LocationModel, LocationModel.id == RoomModel.location_id)
            .where(
                ReservationRoomModel.reservation_id == reservation_id,
                ReservationRoomModel.released_at.is_(None),
            )
            .order_by(ReservationRoomModel.check_in_date, ReservationRoomModel.id)
        )
        account = (
            await self._session.execute(_ACCOUNT_QUERY, {"reservation_id": reservation_id})
        ).one()
        return ReservationEmailContext(
            reservation_id=reservation_id,
            folio=guest.folio,
            guest_name=guest.full_name,
            guest_email=guest.email,
            stays=[
                ReservationEmailStay(
                    room_code=row.code,
                    room_type_name=row.room_type_name,
                    location_name=row.location_name,
                    check_in_date=row.check_in_date,
                    check_out_date=row.check_out_date,
                )
                for row in stays
            ],
            total=account.total,
            paid_total=account.paid_total,
            balance_due=account.balance_due,
        )


class SqlAlchemyEmailLogReader(EmailLogReader):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_by_reservation(self, reservation_id: int) -> list[EmailLogEntry] | None:
        exists = await self._session.scalar(
            select(ReservationModel.id).where(ReservationModel.id == reservation_id)
        )
        if exists is None:
            return None
        rows = await self._session.execute(
            select(
                EmailNotificationModel.id,
                EmailNotificationModel.type,
                EmailNotificationModel.recipient_email,
                EmailNotificationModel.status,
                EmailNotificationModel.created_at,
                EmailNotificationModel.sent_at,
            )
            .where(EmailNotificationModel.reservation_id == reservation_id)
            .order_by(EmailNotificationModel.created_at.desc(), EmailNotificationModel.id.desc())
        )
        return [
            EmailLogEntry(
                id=row.id,
                email_type=row.type,
                recipient_email=row.recipient_email,
                status=row.status,
                created_at=row.created_at,
                sent_at=row.sent_at,
            )
            for row in rows
        ]
