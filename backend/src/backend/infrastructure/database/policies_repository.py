from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.policies import HotelPolicies, PolicyValues
from backend.domain.ports import HotelPoliciesRepository
from backend.infrastructure.database.models import HotelSettingsModel, UserModel


class SqlAlchemyHotelPoliciesRepository(HotelPoliciesRepository):
    """The policies of the hotel of the transaction (`hotel_settings`, one row per hotel).

    Row-level security shows and lets this role change only the row of its own hotel, so neither
    query filters by hand and neither can reach another hotel's policies or time zone.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> HotelPolicies | None:
        row = (
            await self._session.execute(
                # `users.id` is unique across the database, and row-level security hides other hotels' users.
                select(HotelSettingsModel, UserModel.full_name).outerjoin(
                    UserModel, UserModel.id == HotelSettingsModel.updated_by
                )
            )
        ).first()
        if row is None:
            return None
        settings, updated_by_name = row
        return HotelPolicies(
            hotel_id=settings.hotel_id,
            values=PolicyValues(
                deposit_percentage=settings.deposit_percentage,
                hold_hours=settings.hold_hours,
                reschedule_validity_value=settings.reschedule_validity_value,
                reschedule_validity_unit=settings.reschedule_validity_unit,
                check_in_time=settings.check_in_time,
                check_out_time=settings.check_out_time,
                timezone=settings.timezone,
            ),
            updated_by_id=settings.updated_by,
            updated_by_name=updated_by_name,
            updated_at=settings.updated_at,
        )

    async def save(self, values: PolicyValues, updated_by: int | None) -> HotelPolicies:
        await self._session.execute(
            update(HotelSettingsModel).values(
                deposit_percentage=values.deposit_percentage,
                hold_hours=values.hold_hours,
                reschedule_validity_value=values.reschedule_validity_value,
                reschedule_validity_unit=values.reschedule_validity_unit,
                check_in_time=values.check_in_time,
                check_out_time=values.check_out_time,
                timezone=values.timezone,
                updated_by=updated_by,
            )
        )
        self._session.expire_all()  # `updated_at` is set by the database
        saved = await self.get()
        if saved is None:  # the caller loaded the policies in this same transaction
            raise LookupError("The policies disappeared during their update")
        return saved
