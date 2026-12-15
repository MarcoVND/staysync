from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.ports import TenantContext


class PostgresTenantContext(TenantContext):
    """Row-level security scope: `app.hotel_id` lives only until the current transaction ends.

    A pooled connection therefore never keeps the hotel of a previous request.
    Queries are never filtered by hotel by hand; the `tenant_isolation` policies do it.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def activate(self, hotel_id: int) -> None:
        await self._session.execute(
            text("SELECT set_config('app.hotel_id', :hotel_id, true)"),
            {"hotel_id": str(hotel_id)},
        )
