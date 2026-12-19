from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Date, DateTime, Numeric, Row, column, func, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.cash import (
    CashCutRow,
    CashShiftFilters,
    CashShiftSummary,
    ShiftPayment,
    ShiftPaymentLine,
)
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import CashShiftReader
from backend.infrastructure.database.models import (
    HotelSettingsModel,
    LocationModel,
    PaymentLineModel,
    PaymentModel,
    ReservationModel,
    UserModel,
)

# `v_cash_shift_summary` (security invoker: row-level security scopes it to the hotel of the request).
SUMMARY = table(
    "v_cash_shift_summary",
    column("cash_shift_id"),
    column("user_id"),
    column("location_id"),
    column("opened_at", DateTime(timezone=True)),
    column("closed_at", DateTime(timezone=True)),
    column("opening_float", Numeric),
    column("counted_cash", Numeric),
    column("cash_total", Numeric),
    column("transfer_total", Numeric),
    column("terminal_total", Numeric),
    column("expected_cash", Numeric),
    column("cash_difference", Numeric),
)

_SUMMARY_COLUMNS = (
    SUMMARY.c.opening_float,
    SUMMARY.c.cash_total,
    SUMMARY.c.transfer_total,
    SUMMARY.c.terminal_total,
    SUMMARY.c.expected_cash,
    SUMMARY.c.counted_cash,
    SUMMARY.c.cash_difference,
)


def _summary_of(row: Row[Any]) -> CashShiftSummary:
    return CashShiftSummary(
        opening_float=row.opening_float,
        cash_total=row.cash_total,
        transfer_total=row.transfer_total,
        terminal_total=row.terminal_total,
        expected_cash=row.expected_cash,
        counted_cash=row.counted_cash,
        cash_difference=row.cash_difference,
    )


class SqlAlchemyCashShiftReader(CashShiftReader):
    """Cash cuts of the hotel in the transaction of the request; row-level security does the filtering."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_summary(self, shift_id: int) -> CashShiftSummary | None:
        row = (
            await self._session.execute(
                select(*_SUMMARY_COLUMNS).where(SUMMARY.c.cash_shift_id == shift_id)
            )
        ).one_or_none()
        return None if row is None else _summary_of(row)

    async def list_payments(self, shift_id: int) -> Sequence[ShiftPayment]:
        payments = (
            await self._session.execute(
                select(PaymentModel, ReservationModel.folio)
                .join(ReservationModel, ReservationModel.id == PaymentModel.reservation_id)
                .where(PaymentModel.cash_shift_id == shift_id)
                .order_by(PaymentModel.created_at, PaymentModel.id)
            )
        ).all()
        lines_by_payment: dict[int, list[ShiftPaymentLine]] = defaultdict(list)
        if payments:
            lines = await self._session.scalars(
                select(PaymentLineModel)
                .where(PaymentLineModel.payment_id.in_([row.PaymentModel.id for row in payments]))
                .order_by(PaymentLineModel.id)
            )
            for line in lines:
                lines_by_payment[line.payment_id].append(ShiftPaymentLine(line.method, line.amount))
        return [
            ShiftPayment(
                payment_id=row.PaymentModel.id,
                receipt_number=row.PaymentModel.receipt_number,
                created_at=row.PaymentModel.created_at,
                reservation_id=row.PaymentModel.reservation_id,
                folio=row.folio,
                concept=row.PaymentModel.concept,
                lines=lines_by_payment[row.PaymentModel.id],
            )
            for row in payments
        ]

    async def search_closed(
        self, filters: CashShiftFilters, page_request: PageRequest
    ) -> Page[CashCutRow]:
        base = (
            select(SUMMARY.c.cash_shift_id)
            .join(UserModel, UserModel.id == SUMMARY.c.user_id)
            .join(LocationModel, LocationModel.id == SUMMARY.c.location_id)
            .where(SUMMARY.c.closed_at.is_not(None), *self._conditions(filters))
        )
        total = await self._session.scalar(select(func.count()).select_from(base.subquery()))
        rows = (
            await self._session.execute(
                base.with_only_columns(
                    SUMMARY.c.cash_shift_id,
                    SUMMARY.c.user_id,
                    UserModel.full_name.label("user_name"),
                    SUMMARY.c.location_id,
                    LocationModel.name.label("location_name"),
                    SUMMARY.c.opened_at,
                    SUMMARY.c.closed_at,
                    *_SUMMARY_COLUMNS,
                )
                .order_by(SUMMARY.c.closed_at.desc(), SUMMARY.c.cash_shift_id.desc())
                .limit(page_request.page_size)
                .offset(page_request.offset)
            )
        ).all()
        return Page(
            items=tuple(
                CashCutRow(
                    shift_id=row.cash_shift_id,
                    user_id=row.user_id,
                    user_name=row.user_name,
                    location_id=row.location_id,
                    location_name=row.location_name,
                    opened_at=row.opened_at,
                    closed_at=row.closed_at,
                    summary=_summary_of(row),
                )
                for row in rows
            ),
            total=total or 0,
            page=page_request.page,
            page_size=page_request.page_size,
        )

    @staticmethod
    def _conditions(filters: CashShiftFilters) -> list[ColumnElement[bool]]:
        conditions: list[ColumnElement[bool]] = []
        if filters.user_id is not None:
            conditions.append(SUMMARY.c.user_id == filters.user_id)
        if filters.location_id is not None:
            conditions.append(SUMMARY.c.location_id == filters.location_id)
        if filters.date_from is not None or filters.date_to is not None:
            conditions.extend(_closed_day_conditions(filters.date_from, filters.date_to))
        return conditions


def _closed_day_conditions(
    date_from: date | None, date_to: date | None
) -> list[ColumnElement[bool]]:
    """The day the shift was closed, in the time zone of the hotel (its policies)."""
    hotel_timezone = select(HotelSettingsModel.timezone).scalar_subquery()
    closed_day = func.timezone(hotel_timezone, SUMMARY.c.closed_at).cast(Date)
    conditions: list[ColumnElement[bool]] = []
    if date_from is not None:
        conditions.append(closed_day >= date_from)
    if date_to is not None:
        conditions.append(closed_day <= date_to)
    return conditions


__all__ = ["SqlAlchemyCashShiftReader"]
