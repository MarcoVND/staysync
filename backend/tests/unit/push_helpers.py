"""A browser for the push tests: its real keys, and the fakes of the delivery."""

import base64
import os
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from backend.domain.cleaning import StaffNotification
from backend.domain.enums import StaffNotificationType
from backend.domain.ports import (
    PushDeliveryRepository,
    PushDeliveryScopeFactory,
    PushResult,
    PushSender,
)
from backend.domain.push import PushMessage, PushSubscription


def base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


@dataclass
class Browser:
    endpoint: str = "https://fcm.googleapis.com/fcm/send/abc"
    private_key: ec.EllipticCurvePrivateKey = field(
        default_factory=lambda: ec.generate_private_key(ec.SECP256R1())
    )
    secret: bytes = field(default_factory=lambda: os.urandom(16))

    @property
    def p256dh(self) -> str:
        point = self.private_key.public_key().public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint
        )
        return base64url(point)

    @property
    def auth(self) -> str:
        return base64url(self.secret)

    def payload(self) -> dict[str, object]:
        return {"endpoint": self.endpoint, "keys": {"p256dh": self.p256dh, "auth": self.auth}}


def notification(
    kind: StaffNotificationType = StaffNotificationType.TASK_ASSIGNED,
    task_id: int | None = 9,
) -> StaffNotification:
    return StaffNotification(
        id=5,
        user_id=2,
        type=kind,
        title="Tarea asignada",
        body="Limpiar la habitación 101",
        room_id=30,
        cleaning_task_id=task_id,
    )


class FakePushSender(PushSender):
    """Answers each device with its results in order (the last one repeats); without any, it is sent."""

    def __init__(self, results: dict[str, list[PushResult | Exception]] | None = None) -> None:
        self.results = results or {}
        self.sent: list[tuple[str, PushMessage]] = []

    async def send(self, subscription: PushSubscription, message: PushMessage) -> PushResult:
        self.sent.append((subscription.endpoint, message))
        queue = self.results.get(subscription.endpoint, [PushResult.SENT])
        result = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(result, Exception):
            raise result
        return result


class FakeDelivery(PushDeliveryRepository, PushDeliveryScopeFactory):
    def __init__(self, endpoints: Sequence[str]) -> None:
        self.subscriptions = [
            PushSubscription(index, endpoint, "p256dh", "auth")
            for index, endpoint in enumerate(endpoints, start=1)
        ]
        self.sent_at: dict[int, datetime] = {}
        self.deleted: list[int] = []
        self.opened: list[int] = []
        self.is_open = False

    @asynccontextmanager
    async def open(self, hotel_id: int) -> AsyncIterator[PushDeliveryRepository]:
        self.opened.append(hotel_id)
        self.is_open = True
        yield self
        self.is_open = False

    async def list_subscriptions(self, user_id: int) -> list[PushSubscription]:
        return self.subscriptions

    async def mark_sent(self, notification_id: int, sent_at: datetime) -> None:
        self.sent_at[notification_id] = sent_at

    async def delete_subscriptions(self, subscription_ids: Sequence[int]) -> None:
        self.deleted.extend(subscription_ids)
