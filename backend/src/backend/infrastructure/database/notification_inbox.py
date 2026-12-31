from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.notifications import InboxNotification
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import NotificationInbox
from backend.infrastructure.database.models import StaffNotificationModel


class SqlAlchemyNotificationInbox(NotificationInbox):
    """The notices of a user in the transaction of the request: row-level security scopes the hotel."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_page(self, user_id: int, page_request: PageRequest) -> Page[InboxNotification]:
        total = await self._session.scalar(
            select(func.count())
            .select_from(StaffNotificationModel)
            .where(StaffNotificationModel.user_id == user_id)
        )
        rows = await self._session.scalars(
            select(StaffNotificationModel)
            .where(StaffNotificationModel.user_id == user_id)
            # The notices of one operation share `created_at`: the id settles the order between pages.
            .order_by(StaffNotificationModel.created_at.desc(), StaffNotificationModel.id.desc())
            .limit(page_request.page_size)
            .offset(page_request.offset)
        )
        return Page(
            tuple(_to_inbox(row) for row in rows),
            total or 0,
            page_request.page,
            page_request.page_size,
        )

    async def count_unread(self, user_id: int) -> int:
        count = await self._session.scalar(
            select(func.count())
            .select_from(StaffNotificationModel)
            .where(
                StaffNotificationModel.user_id == user_id, StaffNotificationModel.read_at.is_(None)
            )
        )
        return count or 0

    async def mark_read(self, user_id: int, notification_id: int, read_at: datetime) -> bool:
        marked = await self._session.scalar(
            update(StaffNotificationModel)
            .where(
                StaffNotificationModel.id == notification_id,
                StaffNotificationModel.user_id == user_id,
            )
            .values(read_at=func.coalesce(StaffNotificationModel.read_at, read_at))
            .returning(StaffNotificationModel.id)
        )
        return marked is not None

    async def mark_all_read(self, user_id: int, read_at: datetime) -> None:
        await self._session.execute(
            update(StaffNotificationModel)
            .where(
                StaffNotificationModel.user_id == user_id, StaffNotificationModel.read_at.is_(None)
            )
            .values(read_at=read_at)
        )


def _to_inbox(row: StaffNotificationModel) -> InboxNotification:
    return InboxNotification(
        id=row.id,
        type=row.type,
        title=row.title,
        body=row.body,
        cleaning_task_id=row.cleaning_task_id,
        maintenance_report_id=row.maintenance_report_id,
        created_at=row.created_at,
        read_at=row.read_at,
    )
