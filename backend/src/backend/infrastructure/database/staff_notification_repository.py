from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.cleaning import NewStaffNotification, StaffNotification
from backend.domain.ports import StaffNotificationRepository
from backend.infrastructure.database.models import StaffNotificationModel


class SqlAlchemyStaffNotificationRepository(StaffNotificationRepository):
    """The in-app notices in the transaction of the request: row-level security scopes every query."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, notification: NewStaffNotification) -> StaffNotification:
        model = StaffNotificationModel(
            user_id=notification.user_id,
            type=notification.type,
            title=notification.title,
            body=notification.body,
            room_id=notification.room_id,
            cleaning_task_id=notification.cleaning_task_id,
            maintenance_report_id=notification.maintenance_report_id,
        )
        self._session.add(model)
        await self._session.flush()
        return StaffNotification(
            id=model.id,
            user_id=model.user_id,
            type=model.type,
            title=model.title,
            body=model.body,
            room_id=model.room_id,
            cleaning_task_id=model.cleaning_task_id,
            maintenance_report_id=model.maintenance_report_id,
        )
