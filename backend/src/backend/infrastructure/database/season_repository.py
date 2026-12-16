from datetime import date

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.errors import DuplicateNameError
from backend.domain.ports import SeasonRepository
from backend.domain.seasons import Season, SeasonRate, SeasonValues
from backend.infrastructure.database.models import SeasonModel, SeasonRateModel

SEASON_NAME_UNIQUE_INDEX_NAME = "seasons_name_lower_uq"


class SqlAlchemySeasonRepository(SeasonRepository):
    """Seasons of the hotel in the transaction: row-level security filters, never a hand written WHERE."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, *, include_inactive: bool) -> list[Season]:
        query = select(SeasonModel).order_by(SeasonModel.start_date, SeasonModel.id)
        if not include_inactive:
            query = query.where(SeasonModel.is_active.is_(True))
        return await self._load(list((await self._session.scalars(query)).all()))

    async def list_active_covering(self, first_night: date, last_night: date) -> list[Season]:
        query = (
            select(SeasonModel)
            .where(
                SeasonModel.is_active.is_(True),
                SeasonModel.start_date <= last_night,
                SeasonModel.end_date >= first_night,
            )
            .order_by(SeasonModel.start_date, SeasonModel.id)
        )
        return await self._load(list((await self._session.scalars(query)).all()))

    async def get_by_id(self, season_id: int) -> Season | None:
        model = await self._session.scalar(select(SeasonModel).where(SeasonModel.id == season_id))
        if model is None:
            return None
        return (await self._load([model]))[0]

    async def add(self, values: SeasonValues) -> Season:
        model = SeasonModel(
            name=values.name,
            start_date=values.start_date,
            end_date=values.end_date,
            priority=values.priority,
            is_active=values.is_active,
        )
        self._session.add(model)
        try:
            await self._session.flush()
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        await self._insert_rates(model.id, values.rates)
        return await self._reloaded(model.id)

    async def update(self, season_id: int, values: SeasonValues) -> Season:
        try:
            await self._session.execute(
                update(SeasonModel)
                .where(SeasonModel.id == season_id)
                .values(
                    name=values.name,
                    start_date=values.start_date,
                    end_date=values.end_date,
                    priority=values.priority,
                    is_active=values.is_active,
                )
            )
        except IntegrityError as error:
            self._raise_if_duplicate_name(error)
            raise
        await self._session.execute(
            delete(SeasonRateModel).where(SeasonRateModel.season_id == season_id)
        )
        await self._insert_rates(season_id, values.rates)
        return await self._reloaded(season_id)

    async def _insert_rates(self, season_id: int, rates: tuple[SeasonRate, ...]) -> None:
        self._session.add_all(
            SeasonRateModel(
                season_id=season_id,
                room_type_id=rate.room_type_id,
                price_per_night=rate.price_per_night,
            )
            for rate in rates
        )
        await self._session.flush()

    async def _reloaded(self, season_id: int) -> Season:
        season = await self.get_by_id(season_id)
        if season is None:  # the caller saved the season in this same transaction
            raise LookupError(f"Season {season_id} disappeared during its save")
        return season

    async def _load(self, models: list[SeasonModel]) -> list[Season]:
        """Attach the rates of every season with one query, ordered by room type."""
        if not models:
            return []
        rate_rows = await self._session.scalars(
            select(SeasonRateModel)
            .where(SeasonRateModel.season_id.in_([model.id for model in models]))
            .order_by(SeasonRateModel.room_type_id)
        )
        rates_by_season: dict[int, list[SeasonRate]] = {}
        for row in rate_rows:
            rates_by_season.setdefault(row.season_id, []).append(
                SeasonRate(row.room_type_id, row.price_per_night)
            )
        return [
            Season(
                id=model.id,
                name=model.name,
                start_date=model.start_date,
                end_date=model.end_date,
                priority=model.priority,
                rates=tuple(rates_by_season.get(model.id, ())),
                is_active=model.is_active,
            )
            for model in models
        ]

    @staticmethod
    def _raise_if_duplicate_name(error: IntegrityError) -> None:
        if SEASON_NAME_UNIQUE_INDEX_NAME in str(error.orig):
            raise DuplicateNameError from error
