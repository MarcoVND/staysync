from collections import defaultdict
from decimal import Decimal

from sqlalchemy import ColumnElement, Date, Numeric, column, func, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import ReservationReader
from backend.domain.reservations import (
    ReservationAccountSummary,
    ReservationDetail,
    ReservationFilters,
    ReservationNightDetail,
    ReservationPaymentLine,
    ReservationPaymentSummary,
    ReservationRoomDetail,
    ReservationSort,
    ReservationSummary,
    StatusChange,
)
from backend.infrastructure.database.models import (
    GuestModel,
    LocationModel,
    PaymentLineModel,
    PaymentModel,
    ReservationModel,
    ReservationRoomModel,
    ReservationRoomNightModel,
    ReservationStatusHistoryModel,
    RoomModel,
    RoomTypeModel,
    UserModel,
)
from backend.infrastructure.database.text_search import every_term_in_any

ZERO = Decimal("0.00")

# `v_reservation_account` (security invoker: row-level security scopes it to the hotel of the request).
ACCOUNT = table(
    "v_reservation_account",
    column("reservation_id"),
    column("check_in_date", Date),
    column("check_out_date", Date),
    column("lodging_total", Numeric),
    column("charges_total", Numeric),
    column("deposit_required", Numeric),
    column("deposit_paid", Numeric),
    column("paid_total", Numeric),
    column("balance_due", Numeric),
)

_SORT_COLUMNS = {
    ReservationSort.CHECK_IN: ACCOUNT.c.check_in_date,
    ReservationSort.CHECK_OUT: ACCOUNT.c.check_out_date,
    ReservationSort.FOLIO: ReservationModel.folio,
    ReservationSort.TOTAL: ACCOUNT.c.lodging_total + ACCOUNT.c.charges_total,
    ReservationSort.BALANCE: ACCOUNT.c.balance_due,
    ReservationSort.CREATED_AT: ReservationModel.created_at,
}


class SqlAlchemyReservationReader(ReservationReader):
    """Reservations of the hotel in the transaction of the request; row-level security does the filtering."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search(
        self, filters: ReservationFilters, page_request: PageRequest
    ) -> Page[ReservationSummary]:
        base = (
            select(ReservationModel.id)
            .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
            .join(ACCOUNT, ACCOUNT.c.reservation_id == ReservationModel.id)
        )
        if filters.statuses:
            base = base.where(ReservationModel.status.in_(filters.statuses))
        if filters.search_terms:
            base = base.where(
                every_term_in_any(
                    filters.search_terms,
                    (ReservationModel.folio, GuestModel.full_name, GuestModel.phone),
                )
            )
        stay_conditions = self._stay_conditions(filters)
        if stay_conditions:
            base = base.where(
                select(ReservationRoomModel.id)
                .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
                .where(ReservationRoomModel.reservation_id == ReservationModel.id, *stay_conditions)
                .exists()
            )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))

        sort_column = _SORT_COLUMNS[filters.sort]
        direction = sort_column.desc() if filters.descending else sort_column.asc()
        tie_break = ReservationModel.id.desc() if filters.descending else ReservationModel.id.asc()
        rows = (
            await self._session.execute(
                base.with_only_columns(
                    ReservationModel.id,
                    ReservationModel.folio,
                    ReservationModel.status,
                    ReservationModel.guest_id,
                    GuestModel.full_name.label("guest_name"),
                    ReservationModel.hold_expires_at,
                    ACCOUNT.c.check_in_date,
                    ACCOUNT.c.check_out_date,
                    (ACCOUNT.c.lodging_total + ACCOUNT.c.charges_total).label("total"),
                    ACCOUNT.c.paid_total,
                    ACCOUNT.c.balance_due,
                )
                .order_by(direction.nulls_last(), tie_break)
                .limit(page_request.page_size)
                .offset(page_request.offset)
            )
        ).all()
        rooms_by_reservation = await self._rooms_of([row.id for row in rows])
        return Page(
            items=tuple(
                ReservationSummary(
                    id=row.id,
                    folio=row.folio,
                    status=row.status,
                    guest_id=row.guest_id,
                    guest_name=row.guest_name,
                    check_in_date=row.check_in_date,
                    check_out_date=row.check_out_date,
                    room_codes=tuple(code for code, _ in rooms_by_reservation[row.id]),
                    location_names=tuple(
                        dict.fromkeys(name for _, name in rooms_by_reservation[row.id])
                    ),
                    hold_expires_at=row.hold_expires_at,
                    total=row.total,
                    paid_total=row.paid_total,
                    balance_due=row.balance_due,
                )
                for row in rows
            ),
            total=total or 0,
            page=page_request.page,
            page_size=page_request.page_size,
        )

    @staticmethod
    def _stay_conditions(filters: ReservationFilters) -> list[ColumnElement[bool]]:
        """The stay of a room overlaps `[date_from, date_to]` (the check-out day is free) and is in the location."""
        conditions: list[ColumnElement[bool]] = []
        if filters.date_from is not None:
            conditions.append(ReservationRoomModel.check_out_date > filters.date_from)
        if filters.date_to is not None:
            conditions.append(ReservationRoomModel.check_in_date <= filters.date_to)
        if filters.location_id is not None:
            conditions.append(RoomModel.location_id == filters.location_id)
        return conditions

    async def _rooms_of(self, reservation_ids: list[int]) -> dict[int, list[tuple[str, str]]]:
        rooms: dict[int, list[tuple[str, str]]] = defaultdict(list)
        if not reservation_ids:
            return rooms
        rows = await self._session.execute(
            select(ReservationRoomModel.reservation_id, RoomModel.code, LocationModel.name)
            .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
            .join(LocationModel, LocationModel.id == RoomModel.location_id)
            .where(ReservationRoomModel.reservation_id.in_(reservation_ids))
            .order_by(ReservationRoomModel.check_in_date, ReservationRoomModel.id)
        )
        for row in rows:
            rooms[row.reservation_id].append((row.code, row.name))
        return rooms

    async def get_detail(self, reservation_id: int) -> ReservationDetail | None:
        row = (
            await self._session.execute(
                select(
                    ReservationModel,
                    GuestModel.full_name,
                    GuestModel.phone,
                    GuestModel.email,
                    ACCOUNT.c.lodging_total,
                    ACCOUNT.c.charges_total,
                    ACCOUNT.c.deposit_required,
                    ACCOUNT.c.deposit_paid,
                    ACCOUNT.c.paid_total,
                    ACCOUNT.c.balance_due,
                )
                .join(GuestModel, GuestModel.id == ReservationModel.guest_id)
                .join(ACCOUNT, ACCOUNT.c.reservation_id == ReservationModel.id)
                .where(ReservationModel.id == reservation_id)
            )
        ).one_or_none()
        if row is None:
            return None
        reservation = row.ReservationModel
        return ReservationDetail(
            id=reservation.id,
            folio=reservation.folio,
            status=reservation.status,
            source=reservation.source,
            guest_id=reservation.guest_id,
            guest_name=row.full_name,
            guest_phone=row.phone,
            guest_email=row.email,
            deposit_percentage=reservation.deposit_percentage,
            hold_expires_at=reservation.hold_expires_at,
            confirmed_at=reservation.confirmed_at,
            actual_check_in_at=reservation.actual_check_in_at,
            actual_check_out_at=reservation.actual_check_out_at,
            cancellation_type=reservation.cancellation_type,
            cancelled_at=reservation.cancelled_at,
            notes=reservation.notes,
            created_at=reservation.created_at,
            account=ReservationAccountSummary(
                lodging_total=row.lodging_total,
                charges_total=row.charges_total,
                deposit_required=row.deposit_required,
                deposit_paid=row.deposit_paid,
                paid_total=row.paid_total,
                balance_due=row.balance_due,
            ),
            rooms=await self._room_details(reservation_id),
            payments=await self._payment_summaries(reservation_id),
        )

    async def _room_details(self, reservation_id: int) -> tuple[ReservationRoomDetail, ...]:
        rooms = (
            await self._session.execute(
                select(
                    ReservationRoomModel,
                    RoomModel.code,
                    RoomTypeModel.name.label("room_type_name"),
                    LocationModel.id.label("location_id"),
                    LocationModel.name.label("location_name"),
                )
                .join(RoomModel, RoomModel.id == ReservationRoomModel.room_id)
                .join(RoomTypeModel, RoomTypeModel.id == RoomModel.room_type_id)
                .join(LocationModel, LocationModel.id == RoomModel.location_id)
                .where(ReservationRoomModel.reservation_id == reservation_id)
                .order_by(ReservationRoomModel.check_in_date, ReservationRoomModel.id)
            )
        ).all()
        nights: dict[int, list[ReservationNightDetail]] = defaultdict(list)
        night_rows = await self._session.scalars(
            select(ReservationRoomNightModel)
            .where(
                ReservationRoomNightModel.reservation_room_id.in_(
                    [row.ReservationRoomModel.id for row in rooms]
                )
            )
            .order_by(ReservationRoomNightModel.night_date)
        )
        for night in night_rows:
            nights[night.reservation_room_id].append(
                ReservationNightDetail(
                    night=night.night_date,
                    room_rate=night.room_rate,
                    extra_persons=night.extra_persons,
                    extra_person_rate=night.extra_person_rate,
                )
            )
        return tuple(
            ReservationRoomDetail(
                id=row.ReservationRoomModel.id,
                room_id=row.ReservationRoomModel.room_id,
                room_code=row.code,
                room_type_name=row.room_type_name,
                location_id=row.location_id,
                location_name=row.location_name,
                check_in_date=row.ReservationRoomModel.check_in_date,
                check_out_date=row.ReservationRoomModel.check_out_date,
                guests_count=row.ReservationRoomModel.guests_count,
                released_at=row.ReservationRoomModel.released_at,
                nights=tuple(nights[row.ReservationRoomModel.id]),
            )
            for row in rooms
        )

    async def _payment_summaries(
        self, reservation_id: int
    ) -> tuple[ReservationPaymentSummary, ...]:
        rows = await self._session.execute(
            select(PaymentModel, PaymentLineModel.method, PaymentLineModel.amount)
            .join(PaymentLineModel, PaymentLineModel.payment_id == PaymentModel.id)
            .where(PaymentModel.reservation_id == reservation_id)
            .order_by(PaymentModel.id, PaymentLineModel.id)
        )
        payments: dict[int, ReservationPaymentSummary] = {}
        for row in rows:
            payment = row.PaymentModel
            previous = payments.get(payment.id)
            methods = (*previous.methods, row.method) if previous else (row.method,)
            lines = (
                *(previous.lines if previous else ()),
                ReservationPaymentLine(row.method, row.amount),
            )
            payments[payment.id] = ReservationPaymentSummary(
                payment_id=payment.id,
                receipt_number=payment.receipt_number,
                concept=payment.concept,
                created_at=payment.created_at,
                total=(previous.total if previous else ZERO) + row.amount,
                methods=tuple(dict.fromkeys(methods)),
                lines=lines,
            )
        return tuple(payments.values())

    async def list_status_history(self, reservation_id: int) -> list[StatusChange] | None:
        exists = await self._session.scalar(
            select(ReservationModel.id).where(ReservationModel.id == reservation_id)
        )
        if exists is None:
            return None
        rows = await self._session.execute(
            select(ReservationStatusHistoryModel, UserModel.full_name)
            .outerjoin(UserModel, UserModel.id == ReservationStatusHistoryModel.changed_by)
            .where(ReservationStatusHistoryModel.reservation_id == reservation_id)
            .order_by(ReservationStatusHistoryModel.id)
        )
        return [
            StatusChange(
                id=row.ReservationStatusHistoryModel.id,
                from_status=row.ReservationStatusHistoryModel.from_status,
                to_status=row.ReservationStatusHistoryModel.to_status,
                is_rollback=row.ReservationStatusHistoryModel.is_rollback,
                reason=row.ReservationStatusHistoryModel.reason,
                changed_at=row.ReservationStatusHistoryModel.changed_at,
                changed_by_id=row.ReservationStatusHistoryModel.changed_by,
                changed_by_name=row.full_name,
            )
            for row in rows
        ]
