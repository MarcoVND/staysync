"""TEC-09: what a subscription must be, what each notice opens, and the delivery."""

import asyncio
import json
from collections.abc import AsyncIterator, Mapping
from dataclasses import replace
from datetime import UTC, datetime

import http_ece
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from py_vapid import Vapid

from backend.application.push import DeliverPush
from backend.domain.enums import StaffNotificationType
from backend.domain.errors import FieldValidationError
from backend.domain.ports import PushResult
from backend.domain.push import (
    NewPushSubscription,
    PushSubscription,
    push_message_for,
    validate_push_subscription,
)
from backend.infrastructure.config import MissingSettingError
from backend.infrastructure.push import BackgroundTasks, WebPushSender, build_push_sender
from backend.infrastructure.push.vapid_keys import generate_vapid_keys
from tests.unit.fakes import FakeClock
from tests.unit.push_helpers import Browser, FakeDelivery, FakePushSender, notification
from tests.unit.test_settings import settings

NOW = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
PHONE = "https://fcm.googleapis.com/phone"
TABLET = "https://web.push.apple.com/tablet"

# --- Subscription ---


def subscription(**changes: str) -> NewPushSubscription:
    browser = Browser()
    return replace(
        NewPushSubscription(1, browser.endpoint, browser.p256dh, browser.auth), **changes
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc:def",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc",
        "https://wns2-by3p.notify.windows.com/w/?token=abc",
        "https://fcm.googleapis.com:443/fcm/send/abc",
    ],
)
def test_the_push_services_of_the_browsers_are_accepted(endpoint):
    validate_push_subscription(subscription(endpoint=endpoint))


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://localhost/abc",
        "https://169.254.169.254/latest/meta-data",
        "https://evilfcm.googleapis.com/abc",
        "https://fcm.googleapis.com.evil.mx/abc",
        "https://user:pass@fcm.googleapis.com/abc",
        "https://evil.mx\\@fcm.googleapis.com/abc",
        "https://fcm.googleapis.com:8443/abc",
        "https://fcm.googleapis.com:puerto/abc",
        "https://fcm.googleapis.com/a\nb",
        "https://fcm.googleapis.com/" + "a" * 2048,
        "no es una url",
        "",
    ],
)
def test_any_other_address_is_rejected(endpoint):
    with pytest.raises(FieldValidationError) as error:
        validate_push_subscription(subscription(endpoint=endpoint))
    assert error.value.field == "endpoint"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"p256dh_key": "abc"}, "keys.p256dh"),
        ({"p256dh_key": "ñ"}, "keys.p256dh"),
        ({"p256dh_key": "A" * 87}, "keys.p256dh"),
        ({"auth_key": "abc"}, "keys.auth"),
        ({"auth_key": "***"}, "keys.auth"),
    ],
)
def test_the_keys_must_be_the_ones_of_a_browser(changes, field):
    with pytest.raises(FieldValidationError) as error:
        validate_push_subscription(subscription(**changes))
    assert error.value.field == field


# --- Message ---


@pytest.mark.parametrize(
    ("kind", "task_id", "report_id", "path"),
    [
        (StaffNotificationType.TASK_ASSIGNED, 9, None, "/mis-tareas/9"),
        (StaffNotificationType.TASK_ASSIGNED, None, None, "/mis-tareas"),
        (StaffNotificationType.ROOM_DIRTY, 9, None, "/pendientes"),
        (StaffNotificationType.MAINTENANCE_REPORTED, None, 4, "/mantenimiento/4"),
        # Saved before the notices kept their report (HU-46).
        (StaffNotificationType.MAINTENANCE_REPORTED, None, None, "/mantenimiento"),
    ],
)
def test_each_notice_opens_its_screen(kind, task_id, report_id, path):
    message = push_message_for(
        replace(notification(kind, task_id), maintenance_report_id=report_id)
    )

    assert message.path == path
    assert (message.title, message.body) == ("Tarea asignada", "Limpiar la habitación 101")


# --- Delivery ---


def deliver(delivery: FakeDelivery, sender: FakePushSender) -> DeliverPush:
    return DeliverPush(delivery, sender, FakeClock(NOW), retry_delay_seconds=0)


async def test_it_goes_to_every_device_and_is_marked_as_sent():
    delivery, sender = FakeDelivery([PHONE, TABLET]), FakePushSender()

    await deliver(delivery, sender).execute(7, notification())

    assert [endpoint for endpoint, _message in sender.sent] == [PHONE, TABLET]
    assert delivery.sent_at == {5: NOW}
    assert delivery.deleted == []
    assert set(delivery.opened) == {7}


async def test_no_transaction_is_open_while_it_sends():
    delivery = FakeDelivery([PHONE])

    class Sender(FakePushSender):
        async def send(self, subscription, message):
            assert not delivery.is_open
            return await super().send(subscription, message)

    await deliver(delivery, Sender()).execute(7, notification())

    assert delivery.sent_at == {5: NOW}


async def test_a_device_that_is_gone_is_deleted_and_the_others_get_it():
    delivery = FakeDelivery([PHONE, TABLET])

    await deliver(delivery, FakePushSender({PHONE: [PushResult.GONE]})).execute(7, notification())

    assert delivery.deleted == [1]
    assert delivery.sent_at == {5: NOW}


async def test_it_is_not_marked_as_sent_when_the_only_device_is_gone():
    delivery = FakeDelivery([PHONE])

    await deliver(delivery, FakePushSender({PHONE: [PushResult.GONE]})).execute(7, notification())

    assert (delivery.deleted, delivery.sent_at) == ([1], {})


@pytest.mark.parametrize(
    ("results", "attempts", "sent"),
    [
        ([PushResult.RETRY, PushResult.SENT], 2, True),
        ([PushResult.RETRY], 2, False),
        ([PushResult.FAILED], 1, False),
        ([RuntimeError("boom")], 1, False),
    ],
)
async def test_only_a_failure_that_may_pass_is_tried_once_more(results, attempts, sent):
    delivery, sender = FakeDelivery([PHONE]), FakePushSender({PHONE: results})

    await deliver(delivery, sender).execute(7, notification())

    assert len(sender.sent) == attempts
    assert bool(delivery.sent_at) is sent
    assert delivery.deleted == []


async def test_without_devices_nothing_is_sent():
    delivery, sender = FakeDelivery([]), FakePushSender()

    await deliver(delivery, sender).execute(7, notification())

    assert (sender.sent, delivery.sent_at) == ([], {})


async def test_a_database_failure_never_escapes():
    class Broken(FakeDelivery):
        async def list_subscriptions(self, user_id):
            raise RuntimeError("no database")

    await deliver(Broken([PHONE]), FakePushSender()).execute(7, notification())


# --- Background tasks ---


async def test_closing_waits_for_the_work_and_cancels_what_takes_too_long():
    tasks = BackgroundTasks(max_concurrent=1)
    done: list[str] = []

    async def quick() -> None:
        done.append("quick")

    async def endless() -> None:
        await asyncio.sleep(60)
        done.append("endless")

    tasks.start(quick())
    tasks.start(endless())
    tasks.start(quick())
    await tasks.close(timeout_seconds=0.05)

    assert done == ["quick"]


# --- Web Push, against a local server ---


class PushService:
    def __init__(self) -> None:
        self.status = 201
        self.requests: list[tuple[Mapping[str, str], bytes]] = []

    async def handle(self, request: web.Request) -> web.Response:
        self.requests.append((request.headers, await request.read()))
        return web.Response(status=self.status)


@pytest.fixture
async def push_service() -> AsyncIterator[tuple[PushService, str]]:
    service = PushService()
    application = web.Application()
    application.router.add_post("/device", service.handle)
    server = TestServer(application)
    await server.start_server()
    yield service, str(server.make_url("/device"))
    await server.close()


def web_push_sender() -> tuple[WebPushSender, str]:
    keys = generate_vapid_keys()
    return WebPushSender(
        Vapid.from_string(keys.private_key), "mailto:soporte@staysync.test"
    ), keys.public_key


async def test_the_browser_can_read_the_message_and_the_request_is_signed(push_service):
    service, url = push_service
    browser = Browser(url)
    sender, public_key = web_push_sender()

    result = await sender.send(
        PushSubscription(1, url, browser.p256dh, browser.auth), push_message_for(notification())
    )

    assert result is PushResult.SENT
    [(headers, body)] = service.requests
    assert Vapid.verify(headers["Authorization"])
    assert f"k={public_key}" in headers["Authorization"]
    assert (headers["TTL"], headers["Urgency"]) == ("14400", "high")
    clear = http_ece.decrypt(body, private_key=browser.private_key, auth_secret=browser.secret)
    assert json.loads(clear) == {
        "title": "Tarea asignada",
        "body": "Limpiar la habitación 101",
        "path": "/mis-tareas/9",
        "tag": "staff-notification-5",
    }


@pytest.mark.parametrize(
    ("status", "result"),
    [
        (404, PushResult.GONE),
        (410, PushResult.GONE),
        (429, PushResult.RETRY),
        (503, PushResult.RETRY),
        (400, PushResult.FAILED),
        (403, PushResult.FAILED),
    ],
)
async def test_what_the_answer_of_the_push_service_means(push_service, caplog, status, result):
    service, url = push_service
    service.status = status
    browser = Browser(url)
    sender, _public_key = web_push_sender()

    message = push_message_for(notification())
    assert (
        await sender.send(PushSubscription(1, url, browser.p256dh, browser.auth), message) is result
    )
    assert url not in caplog.text


async def test_a_push_service_that_does_not_answer_may_be_tried_again():
    browser = Browser("http://127.0.0.1:1/device")
    sender, _public_key = web_push_sender()

    result = await sender.send(
        PushSubscription(1, browser.endpoint, browser.p256dh, browser.auth),
        push_message_for(notification()),
    )

    assert result is PushResult.RETRY


# --- Settings ---


def vapid(**changes: str) -> dict[str, str]:
    keys = generate_vapid_keys()
    return {
        "vapid_public_key": keys.public_key,
        "vapid_private_key": keys.private_key,
        "vapid_subject": "mailto:soporte@staysync.test",
        **changes,
    }


def test_without_vapid_keys_there_is_no_channel():
    assert build_push_sender(settings()) is None
    assert (
        build_push_sender(settings(vapid_public_key="", vapid_private_key="", vapid_subject=""))
        is None
    )


def test_with_the_three_values_there_is_one():
    assert isinstance(build_push_sender(settings(**vapid())), WebPushSender)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"vapid_public_key": ""}, "STAYSYNC_VAPID_PUBLIC_KEY"),
        ({"vapid_private_key": ""}, "STAYSYNC_VAPID_PRIVATE_KEY"),
        ({"vapid_subject": ""}, "STAYSYNC_VAPID_SUBJECT"),
        ({"vapid_subject": "soporte@staysync.test"}, "mailto:"),
        ({"vapid_public_key": generate_vapid_keys().public_key}, "no corresponde"),
        ({"vapid_private_key": "clave-rota"}, "no es una clave válida"),
    ],
)
def test_a_wrong_configuration_is_explained_without_showing_the_key(changes, message):
    with pytest.raises(MissingSettingError, match=message) as error:
        build_push_sender(settings(**vapid(**changes)))
    assert "clave-rota" not in str(error.value)
