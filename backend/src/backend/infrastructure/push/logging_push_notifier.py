import logging

from backend.domain.cleaning import StaffNotification
from backend.domain.ports import PushNotifier

logger = logging.getLogger(__name__)


class LoggingPushNotifier(PushNotifier):
    """Only writes the push to the log: the stand-in until TEC-09 brings the real channel.

    TEC-09 replaces it in `get_push_notifier` (`api/dependencies.py`) with an implementation that queues the
    push and sends it after the commit. Nothing is sent here, so `push_sent_at` stays empty.
    """

    async def send(self, notification: StaffNotification) -> None:
        logger.info(
            "push (not sent) notification=%s user=%s type=%s task=%s",
            notification.id,
            notification.user_id,
            notification.type,
            notification.cleaning_task_id,
        )
