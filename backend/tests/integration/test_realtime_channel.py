"""TEC-13: NOTIFY reaches the listener of the process, the hub shares it, and GET /api/eventos streams it."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.api import dependencies
from backend.application.realtime import EventHub, EventSubscription
from backend.domain.enums import CleaningTaskStatus, ReservationStatus, RoomStatus
from backend.domain.realtime import RealtimeAudience, RealtimeEvent, RealtimeMessage
from backend.domain.users import UserRole
from backend.infrastructure.config import get_settings
from backend.infrastructure.realtime import (
    REALTIME_CHANNEL,
    ListenerTimings,
    PostgresEventListener,
    PostgresRealtimeEventPublisher,
)
from tests.integration.conftest import APP_DATABASE_URL, CreateLocation, Rooms
from tests.integration.tenancy import TwoHotels, bearer_header
from tests.integration.test_check_out_api import (
    Factory,
    check_out_url,
    execute,
    in_house,
    pay,
    scalar,
    shift,  # noqa: F401 - fixture
)
from tests.unit.fakes import FakeClock

EVENTS_URL = "/api/eventos"


@pytest.fixture
def hub() -> EventHub:
    return EventHub()


@pytest.fixture
async def listener(hub: EventHub) -> AsyncIterator[PostgresEventListener]:
    started = PostgresEventListener(APP_DATABASE_URL, hub)
    await started.start()
    await started.wait_until_listening()
    yield started
    await started.stop()


async def next_message(subscription: EventSubscription, timeout: float = 5) -> RealtimeMessage:
    message = await asyncio.wait_for(subscription.queue.get(), timeout)
    assert message is not None
    return message


async def assert_silence(subscription: EventSubscription, seconds: float = 0.3) -> None:
    await asyncio.sleep(seconds)
    assert subscription.queue.empty()


async def publish_in_transaction(
    factory: async_sessionmaker[AsyncSession], events: list[RealtimeEvent], commit: bool = True
) -> None:
    async with factory() as session:
        transaction = await session.begin()
        await PostgresRealtimeEventPublisher(session).publish(events)
        if commit:
            await transaction.commit()
        else:
            await transaction.rollback()


# --- NOTIFY -> listener -> hub ---


async def test_a_notify_reaches_the_listener_and_is_shared_with_the_subscribers(
    hub: EventHub,
    listener: PostgresEventListener,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
) -> None:
    with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
        await publish_in_transaction(
            app_session_factory,
            [RealtimeEvent.reservation_changed(hotel_id, 41, ReservationStatus.CONFIRMED)],
        )

        message = await next_message(subscription)

    assert (message.name.value, message.hotel_id, message.entity_id) == (
        "reservation.changed",
        hotel_id,
        41,
    )
    assert message.data == {"status": "confirmed"}


async def test_a_rolled_back_transaction_notifies_nobody(
    hub: EventHub,
    listener: PostgresEventListener,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
) -> None:
    with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
        await publish_in_transaction(
            app_session_factory, [RealtimeEvent.reservation_changed(hotel_id, 41)], commit=False
        )
        await assert_silence(subscription)

        await publish_in_transaction(
            app_session_factory, [RealtimeEvent.reservation_changed(hotel_id, 42)]
        )
        assert (await next_message(subscription)).entity_id == 42


async def test_nothing_is_delivered_before_the_commit(
    hub: EventHub,
    listener: PostgresEventListener,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
) -> None:
    with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
        async with app_session_factory() as session:
            transaction = await session.begin()
            await PostgresRealtimeEventPublisher(session).publish(
                [RealtimeEvent.reservation_changed(hotel_id, 41)]
            )
            await assert_silence(subscription)
            await transaction.commit()

        assert (await next_message(subscription)).entity_id == 41


async def test_the_events_of_a_room_carry_its_location_for_the_cleaning_filter(
    hub: EventHub,
    listener: PostgresEventListener,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
    rooms: Rooms,
    session_factory: Factory,
    create_location: CreateLocation,
) -> None:
    location_id = await scalar(
        session_factory, f"SELECT location_id FROM rooms WHERE id = {rooms.first}"
    )
    other_location = await create_location("Otra")
    with (
        hub.subscribe(RealtimeAudience(hotel_id, True, location_id)) as cleaning,
        hub.subscribe(RealtimeAudience(hotel_id, True, other_location)) as other_cleaning,
        hub.subscribe(RealtimeAudience(hotel_id)) as staff,
    ):
        async with app_session_factory() as session, session.begin():
            # The RLS of the hotel applies to the lookup of the rooms: scope the transaction first.
            await session.execute(
                text("SELECT set_config('app.hotel_id', :id, true)"), {"id": str(hotel_id)}
            )
            await PostgresRealtimeEventPublisher(session).publish(
                [
                    RealtimeEvent.room_status_changed(hotel_id, rooms.first, RoomStatus.DIRTY),
                    RealtimeEvent.cleaning_task_changed(
                        hotel_id, 3, rooms.first, CleaningTaskStatus.PENDING
                    ),
                    RealtimeEvent.reservation_changed(hotel_id, 9),
                ]
            )

        assert (await next_message(staff)).name.value == "room.status_changed"
        room_event = await next_message(cleaning)
        task_event = await next_message(cleaning)
        assert room_event.location_ids == (location_id,)
        assert (task_event.name.value, task_event.entity_id, task_event.data["room_id"]) == (
            "cleaning_task.changed",
            3,
            rooms.first,
        )
        await assert_silence(other_cleaning)
        # The reservation event names no location: the cleaning staff never gets it.
        assert (await next_message(staff)).name.value == "cleaning_task.changed"
        assert (await next_message(staff)).name.value == "reservation.changed"
        assert cleaning.queue.empty()


async def test_a_notify_on_the_channel_with_garbage_is_ignored(
    hub: EventHub,
    listener: PostgresEventListener,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
) -> None:
    with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
        async with app_session_factory() as session, session.begin():
            await session.execute(
                text("SELECT pg_notify(:channel, 'esto no es json')"), {"channel": REALTIME_CHANNEL}
            )
        await assert_silence(subscription)


async def test_the_listener_reconnects_when_its_connection_is_killed(
    hub: EventHub,
    session_factory: Factory,
    app_session_factory: async_sessionmaker[AsyncSession],
    hotel_id: int,
) -> None:
    fast = ListenerTimings(reconnect_initial_delay=0.05, health_check_interval=30)
    listener = PostgresEventListener(APP_DATABASE_URL, hub, fast)
    await listener.start()
    await listener.wait_until_listening()
    try:
        with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
            await execute(
                session_factory,
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE query ILIKE 'LISTEN%' AND datname = current_database()",
            )
            # The open streams end (the clients reconnect and refetch)...
            assert await asyncio.wait_for(subscription.queue.get(), 5) is None
            # ...and the new connection listens again.
            await asyncio.sleep(0.3)
            await listener.wait_until_listening()
            await publish_in_transaction(
                app_session_factory, [RealtimeEvent.reservation_changed(hotel_id, 77)]
            )
            assert (await next_message(subscription)).entity_id == 77
    finally:
        await listener.stop()


# --- A use case emits on commit ---


async def test_a_check_out_notifies_when_it_commits_and_a_refused_one_does_not(
    client: httpx.AsyncClient,
    manager_headers: dict[str, str],
    hub: EventHub,
    listener: PostgresEventListener,
    rooms: Rooms,
    shift: int,  # noqa: F811
    session_factory: Factory,
    hotel_id: int,
) -> None:
    reservation_id = await in_house(client, manager_headers, session_factory, rooms.first)
    with hub.subscribe(RealtimeAudience(hotel_id)) as subscription:
        refused = await client.post(check_out_url(reservation_id), headers=manager_headers)
        assert refused.status_code == 409  # the balance is not settled: rolled back
        await assert_silence(subscription)

        assert (await pay(client, manager_headers, reservation_id, "2400.00")).status_code == 201
        assert (await next_message(subscription)).name.value == "reservation.changed"  # the payment
        done = await client.post(check_out_url(reservation_id), headers=manager_headers)
        assert done.status_code == 200, done.text

        received = [await next_message(subscription) for _ in range(3)]

    assert [(message.name.value, message.entity_id) for message in received] == [
        ("reservation.changed", reservation_id),
        ("room.status_changed", rooms.first),
        ("cleaning_task.changed", received[2].entity_id),
    ]
    assert received[1].data == {"status": "dirty", "room_id": rooms.first}
    assert len(received[1].location_ids) == 1
    assert received[2].location_ids == received[1].location_ids


# --- GET /api/eventos ---


@pytest.fixture
def streaming_app(app: FastAPI, hub: EventHub) -> FastAPI:
    app.dependency_overrides[dependencies.get_event_hub] = lambda: hub
    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(
        update={"realtime_heartbeat_interval_seconds": 0.1}
    )
    return app


@pytest.fixture
async def stream_client(streaming_app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=streaming_app), base_url="http://test"
    ) as http_client:
        yield http_client


def parse_events(body: str) -> list[dict[str, str]]:
    events = []
    for block in body.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if not line.startswith(":")
        )
        if fields:
            events.append(fields)
    return events


async def read_stream(
    client: httpx.AsyncClient,
    clock: FakeClock,
    token: str,
    during: float,
    publish: list[RealtimeMessage],
    hub: EventHub,
) -> httpx.Response:
    """The stream lasts what is left of the access token: 1 hour minus `during` seconds ahead."""
    clock.advance(timedelta(hours=1) - timedelta(seconds=during))

    async def publish_later() -> None:
        while hub.subscriber_count == 0:  # the request is still authenticating (slow machines)
            await asyncio.sleep(0.01)
        await asyncio.sleep(during / 3)
        for message in publish:
            hub.dispatch(message)

    task = asyncio.create_task(publish_later())
    response = await client.get(EVENTS_URL, headers=bearer_header(token))
    await task
    return response


def message_of(hotel_id: int, entity_id: int, location_ids: tuple[int, ...]) -> RealtimeMessage:
    return RealtimeMessage(
        f"id-{hotel_id}-{entity_id}",
        RealtimeEvent.room_status_changed(hotel_id, entity_id, RoomStatus.DIRTY).name,
        hotel_id,
        entity_id,
        location_ids,
        {"status": "dirty"},
    )


async def test_the_event_stream_requires_a_session(stream_client: httpx.AsyncClient) -> None:
    assert (await stream_client.get(EVENTS_URL)).status_code == 401
    bad = await stream_client.get(EVENTS_URL, headers=bearer_header("no-es-un-token"))
    assert bad.status_code == 401


async def test_the_stream_has_the_sse_headers_and_delivers_the_events_of_its_hotel_only(
    stream_client: httpx.AsyncClient, two_hotels: TwoHotels, hub: EventHub, clock: FakeClock
) -> None:
    a, b = two_hotels.a, two_hotels.b

    response = await read_stream(
        stream_client,
        clock,
        a.manager.token,
        0.6,
        [
            message_of(a.hotel_id, 1, (a.location_id,)),
            message_of(b.hotel_id, 2, (b.location_id,)),
            message_of(a.hotel_id, 3, ()),
        ],
        hub,
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    events = parse_events(response.text)
    assert [event["event"] for event in events] == ["room.status_changed"] * 2
    assert [json.loads(event["data"])["entity_id"] for event in events] == [1, 3]
    assert [event["id"] for event in events] == [f"id-{a.hotel_id}-1", f"id-{a.hotel_id}-3"]
    assert "Alfa" not in response.text and "Beta" not in response.text


async def test_cleaning_staff_only_receives_the_events_of_its_location(
    stream_client: httpx.AsyncClient, two_hotels: TwoHotels, hub: EventHub, clock: FakeClock
) -> None:
    a = two_hotels.a
    housekeeper = a.users[UserRole.HOUSEKEEPING]

    response = await read_stream(
        stream_client,
        clock,
        housekeeper.token,
        0.6,
        [
            message_of(a.hotel_id, 1, (a.location_id,)),
            message_of(a.hotel_id, 2, (a.location_id + 1000,)),
            message_of(a.hotel_id, 3, ()),
            message_of(two_hotels.b.hotel_id, 4, (a.location_id,)),
        ],
        hub,
    )

    assert response.status_code == 200
    assert [json.loads(event["data"])["entity_id"] for event in parse_events(response.text)] == [1]


async def test_the_stream_sends_the_heartbeat_and_ends_when_the_token_expires(
    stream_client: httpx.AsyncClient, two_hotels: TwoHotels, hub: EventHub, clock: FakeClock
) -> None:
    response = await read_stream(stream_client, clock, two_hotels.a.manager.token, 0.6, [], hub)

    assert response.status_code == 200
    assert response.text.startswith(": connected\n\n")
    assert response.text.count(": ping\n\n") >= 2
    assert hub.subscriber_count == 0
