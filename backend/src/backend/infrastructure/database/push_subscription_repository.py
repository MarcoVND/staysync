from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import datetime

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.ports import (
    PushDeliveryRepository,
    PushDeliveryScopeFactory,
    PushSubscriptionRepository,
)
from backend.domain.push import NewPushSubscription, PushSubscription
from backend.infrastructure.database.models import (
    PushSubscriptionModel,
    StaffNotificationModel,
    UserModel,
)
from backend.infrastructure.database.tenant_context import hotel_transaction


class SqlAlchemyPushSubscriptionRepository(PushSubscriptionRepository):
    """The devices in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, subscription: NewPushSubscription) -> bool:
        values = {
            "user_id": subscription.user_id,
            "p256dh_key": subscription.p256dh_key,
            "auth_key": subscription.auth_key,
            "user_agent": subscription.user_agent,
        }
        # The endpoint is unique across hotels, but row-level security hides the rows of the others: the insert
        # that does nothing and the update that finds nothing mean it is in another hotel.
        inserted = await self._session.scalar(
            insert(PushSubscriptionModel)
            .values(endpoint=subscription.endpoint, **values)
            .on_conflict_do_nothing(index_elements=[PushSubscriptionModel.endpoint])
            .returning(PushSubscriptionModel.id)
        )
        if inserted is not None:
            return True
        updated = await self._session.scalar(
            update(PushSubscriptionModel)
            .where(PushSubscriptionModel.endpoint == subscription.endpoint)
            .values(**values)
            .returning(PushSubscriptionModel.id)
        )
        return updated is not None

    async def delete(self, user_id: int, endpoint: str) -> None:
        await self._session.execute(
            delete(PushSubscriptionModel).where(
                PushSubscriptionModel.user_id == user_id,
                PushSubscriptionModel.endpoint == endpoint,
            )
        )


class SqlAlchemyPushDeliveryRepository(PushDeliveryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_subscriptions(self, user_id: int) -> list[PushSubscription]:
        rows = await self._session.scalars(
            select(PushSubscriptionModel)
            .join(UserModel, UserModel.id == PushSubscriptionModel.user_id)
            .where(PushSubscriptionModel.user_id == user_id, UserModel.is_active)
            .order_by(PushSubscriptionModel.id)
        )
        return [
            PushSubscription(
                id=row.id, endpoint=row.endpoint, p256dh_key=row.p256dh_key, auth_key=row.auth_key
            )
            for row in rows
        ]

    async def mark_sent(self, notification_id: int, sent_at: datetime) -> None:
        await self._session.execute(
            update(StaffNotificationModel)
            .where(StaffNotificationModel.id == notification_id)
            .values(push_sent_at=sent_at)
        )

    async def delete_subscriptions(self, subscription_ids: Sequence[int]) -> None:
        await self._session.execute(
            delete(PushSubscriptionModel).where(PushSubscriptionModel.id.in_(subscription_ids))
        )


class SqlAlchemyPushDeliveryScopeFactory(PushDeliveryScopeFactory):
    """A transaction with the hotel set through the tenant context (row-level security)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    @asynccontextmanager
    async def open(self, hotel_id: int) -> AsyncIterator[PushDeliveryRepository]:
        async with hotel_transaction(self._session_factory, hotel_id) as session:
            yield SqlAlchemyPushDeliveryRepository(session)
