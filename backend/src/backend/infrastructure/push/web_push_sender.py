import json
import logging

import aiohttp
from py_vapid import Vapid
from pywebpush import WebPushException, webpush_async

from backend.domain.ports import PushResult, PushSender
from backend.domain.push import PushMessage, PushSubscription

logger = logging.getLogger(__name__)

REQUEST_TIMEOUT_SECONDS = 10.0
# How long the push service keeps the message for a phone that is off or without signal: a notice of
# this morning is of no use tomorrow.
TIME_TO_LIVE_SECONDS = 4 * 60 * 60

GONE_STATUSES = frozenset({404, 410})
TOO_MANY_REQUESTS = 429
SERVER_ERROR = 500


class WebPushSender(PushSender):
    """Web Push with VAPID: the message travels encrypted with the keys of the browser."""

    def __init__(self, vapid: Vapid, subject: str) -> None:
        self._vapid = vapid
        self._subject = subject

    async def send(self, subscription: PushSubscription, message: PushMessage) -> PushResult:
        try:
            await webpush_async(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh_key, "auth": subscription.auth_key},
                },
                data=json.dumps(
                    {
                        "title": message.title,
                        "body": message.body,
                        "path": message.path,
                        "tag": message.tag,
                    }
                ),
                vapid_private_key=self._vapid,
                # A new dictionary every time: the library writes the audience and the expiry in it.
                vapid_claims={"sub": self._subject},
                headers={"Urgency": "high"},
                ttl=TIME_TO_LIVE_SECONDS,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT_SECONDS),
            )
        except WebPushException as error:
            return self._result_of(subscription, error.status_code)
        except (aiohttp.ClientError, TimeoutError) as error:
            logger.warning("Push to subscription %s failed: %r", subscription.id, error)
            return PushResult.RETRY
        return PushResult.SENT

    def _result_of(self, subscription: PushSubscription, status: int | None) -> PushResult:
        if status in GONE_STATUSES:
            return PushResult.GONE
        # Never the endpoint nor the answer in the log: whoever has the endpoint can address the device.
        logger.warning("The push service answered %s to subscription %s", status, subscription.id)
        if status == TOO_MANY_REQUESTS or (status is not None and status >= SERVER_ERROR):
            return PushResult.RETRY
        return PushResult.FAILED
