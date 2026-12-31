"""TEC-09: /api/push and the push that goes out after the commit."""

import httpx
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from sqlalchemy import text

from backend.api import dependencies
from backend.application.push import DeliverPush
from backend.domain.ports import PushResult
from backend.domain.users import UserRole
from backend.infrastructure.config import get_settings
from backend.infrastructure.database.push_subscription_repository import (
    SqlAlchemyPushDeliveryScopeFactory,
)
from backend.infrastructure.push import BackgroundPushNotifier, BackgroundTasks
from tests.integration.conftest import CreateRoom, CreateUser, bearer, login
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_cleaning_assignment_api import rows
from tests.integration.test_cleaning_taking_api import Factory, Hotel
from tests.integration.test_cleaning_taking_api import hotel as hotel
from tests.integration.test_cleaning_taking_api import mari as mari
from tests.unit.push_helpers import Browser, FakePushSender, notification

URL = "/api/push/suscripciones"
KEY_URL = "/api/push/clave-publica"


@pytest.fixture
def sender(app: FastAPI) -> FakePushSender:
    fake = FakePushSender()
    app.dependency_overrides[dependencies.get_push_sender] = lambda: fake
    return fake


@pytest.fixture
async def tasks(app: FastAPI) -> BackgroundTasks:
    background = BackgroundTasks()
    app.dependency_overrides[dependencies.get_background_tasks] = lambda: background
    return background


async def owners(session_factory: Factory) -> list[tuple[int, str]]:
    return await rows(
        session_factory, "SELECT user_id, endpoint FROM push_subscriptions ORDER BY id"
    )


async def remove(client: httpx.AsyncClient, headers: dict[str, str], endpoint: str):
    return await client.request("DELETE", URL, headers=headers, json={"endpoint": endpoint})


# --- Public key ---


async def test_the_public_key_is_null_until_the_server_has_keys(
    app: FastAPI, client: httpx.AsyncClient, mari: dict[str, str]
):
    assert (await client.get(KEY_URL, headers=mari)).json() == {"public_key": None}

    configured = get_settings().model_copy(
        update={
            "vapid_public_key": "publica",
            "vapid_private_key": SecretStr("privada"),
            "vapid_subject": "mailto:a@b.mx",
        }
    )
    app.dependency_overrides[get_settings] = lambda: configured

    response = await client.get(KEY_URL, headers=mari)

    assert response.json() == {"public_key": "publica"}


async def test_it_needs_a_session(client: httpx.AsyncClient):
    assert (await client.get(KEY_URL)).status_code == 401
    assert (await client.post(URL, json=Browser().payload())).status_code == 401
    assert (await remove(client, {}, "x")).status_code == 401


# --- Subscriptions ---


async def test_registering_twice_keeps_one_device_with_the_latest_keys(
    client: httpx.AsyncClient, mari: dict[str, str], hotel: Hotel, session_factory: Factory
):
    first, second = Browser(), Browser()
    headers = {**mari, "User-Agent": "Celular de Mari"}

    for browser in (first, second):
        response = await client.post(URL, headers=headers, json=browser.payload())
        assert response.status_code == 204, response.text

    assert await rows(
        session_factory,
        "SELECT user_id, p256dh_key, auth_key, user_agent FROM push_subscriptions",
    ) == [(hotel.users["Mari"], second.p256dh, second.auth, "Celular de Mari")]


async def test_a_shared_phone_belongs_to_whoever_used_it_last(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    create_user: CreateUser,
    session_factory: Factory,
):
    reception = await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    phone = Browser()
    await client.post(URL, headers=mari, json=phone.payload())

    headers = bearer(await login(client, "recepcion@hotel.mx"))
    response = await client.post(URL, headers=headers, json=phone.payload())

    assert response.status_code == 204
    assert await owners(session_factory) == [(reception, phone.endpoint)]


async def test_the_device_of_another_hotel_answers_409_and_does_not_change(
    client: httpx.AsyncClient, two_hotels: TwoHotels, session_factory: Factory
):
    phone = Browser()
    a, b = two_hotels.a.manager, two_hotels.b.manager
    await client.post(URL, headers=bearer_header(a.token), json=phone.payload())

    response = await client.post(URL, headers=bearer_header(b.token), json=phone.payload())
    await remove(client, bearer_header(b.token), phone.endpoint)

    assert response.status_code == 409
    assert response.json()["code"] == "push_subscription_taken"
    assert await owners(session_factory) == [(a.id, phone.endpoint)]


async def test_an_address_that_is_not_a_push_service_answers_422(
    client: httpx.AsyncClient, mari: dict[str, str], session_factory: Factory
):
    response = await client.post(
        URL, headers=mari, json=Browser("https://interno.staysync.mx/x").payload()
    )

    assert response.status_code == 422
    assert list(response.json()["details"]) == ["endpoint"]
    assert await owners(session_factory) == []


async def test_a_user_only_removes_their_own_device_and_may_repeat_it(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    create_user: CreateUser,
    session_factory: Factory,
):
    await create_user(email="recepcion@hotel.mx", role=UserRole.RECEPTIONIST)
    other = bearer(await login(client, "recepcion@hotel.mx"))
    phone = Browser()
    await client.post(URL, headers=mari, json=phone.payload())

    assert (await remove(client, other, phone.endpoint)).status_code == 204
    assert len(await owners(session_factory)) == 1
    for _ in range(2):
        assert (await remove(client, mari, phone.endpoint)).status_code == 204
    assert await owners(session_factory) == []


# --- Sending ---


async def report_failure(client, headers, room_id: int):
    return await client.post(
        "/api/mantenimiento",
        headers=headers,
        data={"room_id": str(room_id), "description": "Fuga en el baño"},
    )


async def test_the_manager_gets_the_push_of_a_failure_and_the_gone_device_is_deleted(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: Factory,
    sender: FakePushSender,
    tasks: BackgroundTasks,
):
    room = await create_room(hotel.centro, hotel.room_type, "101")
    phone, old = Browser(), Browser("https://web.push.apple.com/viejo")
    for browser in (phone, old):
        await client.post(URL, headers=manager_headers, json=browser.payload())
    sender.results[old.endpoint] = [PushResult.GONE]

    response = await report_failure(client, mari, room)
    await tasks.wait()

    assert response.status_code == 201, response.text
    assert {endpoint for endpoint, _message in sender.sent} == {phone.endpoint, old.endpoint}
    message = sender.sent[0][1]
    assert (message.title, message.path) == (
        "Falla reportada",
        f"/mantenimiento/{response.json()['id']}",
    )
    assert [endpoint for _owner, endpoint in await owners(session_factory)] == [phone.endpoint]
    assert await rows(
        session_factory, "SELECT push_sent_at IS NOT NULL FROM staff_notifications"
    ) == [(True,)]


async def test_a_recipient_without_devices_leaves_the_notice_without_push(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    manager_headers: dict[str, str],
    hotel: Hotel,
    create_room: CreateRoom,
    session_factory: Factory,
    sender: FakePushSender,
    tasks: BackgroundTasks,
):
    room = await create_room(hotel.centro, hotel.room_type, "101")
    # Mari's own phone: the notice is for the managers.
    await client.post(URL, headers=mari, json=Browser().payload())

    assert (await report_failure(client, mari, room)).status_code == 201
    await tasks.wait()

    assert sender.sent == []
    assert await rows(session_factory, "SELECT push_sent_at FROM staff_notifications") == [(None,)]


async def test_an_inactive_user_has_no_devices_to_send_to(
    client: httpx.AsyncClient,
    mari: dict[str, str],
    hotel: Hotel,
    hotel_id: int,
    session_factory: Factory,
    app_session_factory: Factory,
):
    await client.post(URL, headers=mari, json=Browser().payload())
    scopes = SqlAlchemyPushDeliveryScopeFactory(app_session_factory)
    async with scopes.open(hotel_id) as repository:
        assert len(await repository.list_subscriptions(hotel.users["Mari"])) == 1

    await _deactivate(session_factory, hotel.users["Mari"])

    async with scopes.open(hotel_id) as repository:
        assert await repository.list_subscriptions(hotel.users["Mari"]) == []


async def _deactivate(session_factory: Factory, user_id: int) -> None:
    async with session_factory() as session, session.begin():
        await session.execute(
            text("UPDATE users SET is_active = false WHERE id = :id"), {"id": user_id}
        )


class RecordingDeliver(DeliverPush):
    def __init__(self) -> None:
        self.delivered: list[int] = []

    async def execute(self, hotel_id, notification) -> None:
        self.delivered.append(notification.id)


@pytest.mark.parametrize("commits", [True, False])
async def test_it_goes_out_only_after_the_commit(app_session_factory: Factory, commits: bool):
    deliver, tasks = RecordingDeliver(), BackgroundTasks()
    async with app_session_factory() as session:
        await session.begin()
        notifier = BackgroundPushNotifier(session, 1, deliver, tasks)
        async with session.begin_nested():
            await notifier.send(notification())
        await tasks.wait()
        assert deliver.delivered == []  # the savepoint was released, the transaction is still open

        await (session.commit() if commits else session.rollback())

    await tasks.wait()
    assert deliver.delivered == ([5] if commits else [])
