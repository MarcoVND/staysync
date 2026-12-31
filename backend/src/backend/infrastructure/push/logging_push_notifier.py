import logging

from backend.domain.cleaning import StaffNotification
from backend.domain.ports import PushNotifier

logger = logging.getLogger(__name__)


class LoggingPushNotifier(PushNotifier):
    """Only writes the push to the log: what the API uses without VAPID keys. `push_sent_at` stays empty."""

    async def send(self, notification: StaffNotification) -> None:
        logger.info(
            "push (not sent: no VAPID keys) notification=%s user=%s type=%s task=%s",
            notification.id,
            notification.user_id,
            notification.type,
            notification.cleaning_task_id,
        )
