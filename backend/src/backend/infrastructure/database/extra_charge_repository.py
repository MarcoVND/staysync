from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import DuplicateNameError
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from backend.domain.ports import ExtraChargeRepository
from backend.infrastructure.database.models import ExtraChargeTypeModel

EXTRA_CHARGE_NAME_UNIQUE_INDEX_NAME = "extra_charge_types_name_lower_uq"


def _to_extra_charge(model: ExtraChargeTypeModel) -> ExtraCharge:
    return ExtraCharge(
        id=model.id,
        name=model.name,
        suggested_amount=model.suggested_amount,
        system_code=model.system_code,
        is_active=model.is_active,
    )


class SqlAlchemyExtraChargeRepository(ExtraChargeRepository):
    """The catalog of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, *, include_inactive: bool) -> list[ExtraCharge]:
        query = select(ExtraChargeTypeModel).order_by(
            func.lower(ExtraChargeTypeModel.name), ExtraChargeTypeModel.id
        )
        if not include_inactive:
            query = query.where(ExtraChargeTypeModel.is_active.is_(True))
        return [_to_extra_charge(model) for model in await self._session.scalars(query)]

    async def get_by_id(self, extra_charge_id: int) -> ExtraCharge | None:
        model = await self._session.scalar(
            select(ExtraChargeTypeModel).where(ExtraChargeTypeModel.id == extra_charge_id)
        )
        return _to_extra_charge(model) if model is not None else None

    async def get_by_system_code(self, system_code: str) -> ExtraCharge | None:
        model = await self._session.scalar(
            select(ExtraChargeTypeModel).where(ExtraChargeTypeModel.system_code == system_code)
        )
        return _to_extra_charge(model) if model is not None else None

    async def add(self, values: ExtraChargeValues) -> ExtraCharge:
        model = ExtraChargeTypeModel(
            name=values.name,
            suggested_amount=values.suggested_amount,
            is_active=values.is_active,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        await self._session.refresh(model)
        return _to_extra_charge(model)

    async def update(self, extra_charge_id: int, values: ExtraChargeValues) -> ExtraCharge:
        try:
            await self._session.execute(
                update(ExtraChargeTypeModel)
                .where(ExtraChargeTypeModel.id == extra_charge_id)
                .values(
                    name=values.name,
                    suggested_amount=values.suggested_amount,
                    is_active=values.is_active,
                )
            )
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        updated = await self.get_by_id(extra_charge_id)
        if updated is None:  # the caller loaded the charge in this same transaction
            raise LookupError(f"Extra charge {extra_charge_id} disappeared during its update")
        return updated

    @staticmethod
    def _raise_if_duplicate_name(error: IntegrityError) -> None:
        if EXTRA_CHARGE_NAME_UNIQUE_INDEX_NAME in str(error.orig):
            raise DuplicateNameError from error
