from datetime import datetime

from sqlalchemy import func, insert, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.domain.emails import NewEmail, QueuedEmail
from backend.domain.enums import EmailStatus
from backend.domain.hotels import ActiveHotel
from backend.domain.ports import ActiveHotelDirectory, EmailOutbox, EmailQueue
from backend.infrastructure.database.models import EmailNotificationModel

_DUE_AT = func.coalesce(
    EmailNotificationModel.next_attempt_at,
    EmailNotificationModel.scheduled_for,
    EmailNotificationModel.created_at,
)


class SqlAlchemyEmailQueue(EmailQueue):
    """Inserts in the session (transaction) of the business operation; `hotel_id` is the column default."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(self, email: NewEmail) -> int:
        result = await self._session.execute(
            insert(EmailNotificationModel)
            .values(
                type=email.email_type,
                recipient_email=email.recipient_email,
                template_data=dict(email.template_data),
                reservation_id=email.reservation_id,
                payment_id=email.payment_id,
                user_id=email.user_id,
                scheduled_for=email.scheduled_for,
            )
            .returning(EmailNotificationModel.id)
        )
        return result.scalar_one()


class SqlAlchemyEmailOutbox(EmailOutbox):
    """Worker side of the queue. Row-level security limits every query to the hotel of the transaction."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def claim_due(self, now: datetime, limit: int) -> list[QueuedEmail]:
        rows = await self._session.execute(
            select(
                EmailNotificationModel.id,
                EmailNotificationModel.hotel_id,
                EmailNotificationModel.type,
                EmailNotificationModel.recipient_email,
                EmailNotificationModel.template_data,
                EmailNotificationModel.attempt_count,
            )
            .where(EmailNotificationModel.status == EmailStatus.QUEUED, now >= _DUE_AT)
            .order_by(_DUE_AT, EmailNotificationModel.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [
            QueuedEmail(
                id=row.id,
                hotel_id=row.hotel_id,
                email_type=row.type,
                recipient_email=row.recipient_email,
                template_data=row.template_data,
                attempt_count=row.attempt_count,
            )
            for row in rows
        ]

    async def record_sent(
        self, email: QueuedEmail, provider_message_id: str, sent_at: datetime
    ) -> None:
        await self._update(
            email,
            status=EmailStatus.SENT,
            provider_message_id=provider_message_id,
            sent_at=sent_at,
            error_message=None,
            next_attempt_at=None,
            template_data=email.data_without_secrets(),
        )

    async def record_retry(
        self, email: QueuedEmail, error_message: str, next_attempt_at: datetime
    ) -> None:
        await self._update(
            email,
            attempt_count=email.attempt_count + 1,
            next_attempt_at=next_attempt_at,
            error_message=error_message,
        )

    async def record_failed(self, email: QueuedEmail, error_message: str) -> None:
        await self._update(
            email,
            status=EmailStatus.FAILED,
            error_message=error_message,
            next_attempt_at=None,
            template_data=email.data_without_secrets(),
        )

    async def _update(self, email: QueuedEmail, **values: object) -> None:
        await self._session.execute(
            update(EmailNotificationModel)
            .where(EmailNotificationModel.id == email.id)
            .values(**values)
        )


class SqlAlchemyActiveHotelDirectory(ActiveHotelDirectory):
    """Uses `jobs_active_hotels()`, a SECURITY DEFINER function: it needs no tenant context."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def list_active(self) -> list[ActiveHotel]:
        async with self._session_factory() as session, session.begin():
            rows = await session.execute(
                text("SELECT hotel_id, timezone FROM jobs_active_hotels()")
            )
            return [ActiveHotel(id=row.hotel_id, timezone=row.timezone) for row in rows]
