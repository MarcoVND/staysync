from datetime import datetime
from decimal import Decimal

from sqlalchemy import ColumnElement, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.cash import CashShift, OpenShiftAlreadyExistsError
from backend.domain.ports import CashShiftRepository
from backend.infrastructure.database.models import CashShiftModel, LocationModel

ONE_OPEN_SHIFT_PER_USER_INDEX_NAME = "cash_shifts_one_open_per_user"


class SqlAlchemyCashShiftRepository(CashShiftRepository):
    """Cash shifts of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_open_by_user(self, user_id: int) -> CashShift | None:
        return await self._find(
            CashShiftModel.user_id == user_id, CashShiftModel.closed_at.is_(None)
        )

    async def open(
        self, user_id: int, location_id: int, opening_float: Decimal, opened_at: datetime
    ) -> CashShift:
        model = CashShiftModel(
            user_id=user_id,
            location_id=location_id,
            opening_float=opening_float,
            opened_at=opened_at,
        )
        try:
            # A savepoint: the lost race must leave the transaction usable to load the winner.
            async with self._session.begin_nested():
                self._session.add(model)
                await self._session.flush()
        except IntegrityError as error:
            if ONE_OPEN_SHIFT_PER_USER_INDEX_NAME in str(error.orig):
                raise OpenShiftAlreadyExistsError from error
            raise
        shift = await self._find(CashShiftModel.id == model.id)
        if shift is None:  # it was just inserted in this same transaction
            raise LookupError(f"Cash shift {model.id} disappeared after opening")
        return shift

    async def _find(self, *conditions: ColumnElement[bool]) -> CashShift | None:
        row = (
            await self._session.execute(
                select(CashShiftModel, LocationModel.name)
                .join(LocationModel, LocationModel.id == CashShiftModel.location_id)
                .where(*conditions)
            )
        ).one_or_none()
        if row is None:
            return None
        model, location_name = row
        return CashShift(
            id=model.id,
            user_id=model.user_id,
            location_id=model.location_id,
            location_name=location_name,
            opening_float=model.opening_float,
            opened_at=model.opened_at,
            closed_at=model.closed_at,
        )
