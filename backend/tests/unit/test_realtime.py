"""TEC-13: the audience filter, the wire format and the limit of the payload, the hub and the stream."""

import asyncio
import json

import pytest

from backend.api.event_stream import (
    CONNECTED_COMMENT,
    HEARTBEAT_COMMENT,
    format_server_sent_event,
    stream_events,
)
from backend.application.realtime import EventHub
from backend.domain.enums import CleaningTaskStatus, ReservationStatus, RoomStatus
from backend.domain.realtime import (
    MAX_PAYLOAD_BYTES,
    InvalidRealtimeMessageError,
    RealtimeAudience,
    RealtimeEvent,
    RealtimeEventName,
    RealtimeMessage,
)


def message(
    hotel_id: int = 1,
    location_ids: tuple[int, ...] = (),
    name: RealtimeEventName = RealtimeEventName.ROOM_STATUS_CHANGED,
    message_id: str = "m1",
) -> RealtimeMessage:
    return RealtimeMessage(message_id, name, hotel_id, 7, location_ids, {"status": "dirty"})


# --- Audience ---


def test_staff_receives_every_event_of_its_hotel_and_none_of_another() -> None:
    audience = RealtimeAudience(hotel_id=1)

    assert audience.accepts(message(hotel_id=1))
    assert audience.accepts(message(hotel_id=1, location_ids=(3,)))
    assert not audience.accepts(message(hotel_id=2))


def test_cleaning_staff_only_receives_the_events_of_its_location() -> None:
    audience = RealtimeAudience(hotel_id=1, location_restricted=True, location_id=3)

    assert audience.accepts(message(location_ids=(3,)))
    assert audience.accepts(message(location_ids=(2, 3)))
    assert not audience.accepts(message(location_ids=(4,)))
    assert not audience.accepts(message(location_ids=()))
    assert not audience.accepts(message(hotel_id=2, location_ids=(3,)))


def test_cleaning_staff_without_location_receives_nothing() -> None:
    audience = RealtimeAudience(hotel_id=1, location_restricted=True, location_id=None)

    assert not audience.accepts(message(location_ids=(3,)))


def test_a_personal_event_only_reaches_its_user_whatever_their_location() -> None:
    personal = RealtimeMessage.from_event(RealtimeEvent.notification_created(1, 8, user_id=5), "x")

    assert RealtimeAudience(1, user_id=5).accepts(personal)
    assert RealtimeAudience(1, True, location_id=None, user_id=5).accepts(personal)
    assert not RealtimeAudience(1, user_id=6).accepts(personal)
    assert not RealtimeAudience(1).accepts(personal)
    assert not RealtimeAudience(2, user_id=5).accepts(personal)


# --- Wire format ---


def test_the_recipient_travels_between_processes_but_not_to_the_browser() -> None:
    personal = RealtimeMessage.from_event(RealtimeEvent.notification_created(1, 8, user_id=5), "x")

    assert RealtimeMessage.from_json(personal.to_json()) == personal
    assert "user_id" not in format_server_sent_event(personal)


def test_a_reduced_personal_event_is_still_personal() -> None:
    huge = RealtimeMessage(
        "x",
        RealtimeEventName.NOTIFICATION_CREATED,
        1,
        8,
        location_ids=tuple(range(10_000)),
        user_id=5,
    )

    reduced = RealtimeMessage.from_json(huge.to_json())

    assert (reduced.truncated, reduced.user_id) == (True, 5)


def test_an_event_becomes_a_message_with_the_minimum_data() -> None:
    event = RealtimeEvent.room_status_changed(1, 9, RoomStatus.DIRTY, location_ids=(3,))

    payload = json.loads(RealtimeMessage.from_event(event, "abc").to_json())

    assert payload == {
        "id": "abc",
        "type": "room.status_changed",
        "hotel_id": 1,
        "location_ids": [3],
        "entity_id": 9,
        "data": {"status": "dirty", "room_id": 9},
        "truncated": False,
    }


def test_event_names_are_the_ones_of_the_contract() -> None:
    assert {name.value for name in RealtimeEventName} == {
        "reservation.changed",
        "room.status_changed",
        "cleaning_task.changed",
        "maintenance_report.changed",
        "notification.created",
    }
    assert (
        RealtimeEvent.cleaning_task_changed(1, 5, 9, CleaningTaskStatus.PENDING).name
        == RealtimeEventName.CLEANING_TASK_CHANGED
    )
    assert RealtimeEvent.reservation_changed(1, 4).status is None
    assert (
        RealtimeEvent.reservation_changed(1, 4, ReservationStatus.CONFIRMED).status == "confirmed"
    )


def test_a_message_survives_the_round_trip() -> None:
    original = RealtimeMessage.from_event(
        RealtimeEvent.cleaning_task_changed(1, 5, 9, CleaningTaskStatus.PENDING, location_ids=(3,)),
        "abc",
    )

    assert RealtimeMessage.from_json(original.to_json()) == original


@pytest.mark.parametrize("text", ["", "no json", "[]", '{"id": "x"}', '{"type": "otro"}'])
def test_a_malformed_payload_is_refused(text: str) -> None:
    with pytest.raises(InvalidRealtimeMessageError):
        RealtimeMessage.from_json(text)


def test_an_oversized_payload_is_reduced_below_the_limit_and_hides_the_locations() -> None:
    huge = RealtimeMessage(
        "abc",
        RealtimeEventName.RESERVATION_CHANGED,
        1,
        4,
        location_ids=tuple(range(10_000)),
        data={"status": "confirmed"},
    )

    encoded = huge.to_json()

    assert len(encoded.encode()) < MAX_PAYLOAD_BYTES <= 8000
    reduced = RealtimeMessage.from_json(encoded)
    assert reduced.truncated
    assert (reduced.id, reduced.name, reduced.hotel_id, reduced.entity_id) == (
        "abc",
        RealtimeEventName.RESERVATION_CHANGED,
        1,
        4,
    )
    assert reduced.location_ids == ()
    assert not RealtimeAudience(1, location_restricted=True, location_id=5).accepts(reduced)
    assert RealtimeAudience(1).accepts(reduced)


def test_a_normal_payload_is_not_reduced() -> None:
    assert not RealtimeMessage.from_json(message(location_ids=(3,)).to_json()).truncated


# --- Hub ---


def test_the_hub_delivers_only_to_the_matching_audiences() -> None:
    hub = EventHub()
    with (
        hub.subscribe(RealtimeAudience(1)) as staff,
        hub.subscribe(RealtimeAudience(2)) as other_hotel,
        hub.subscribe(RealtimeAudience(1, True, 3)) as cleaning,
        hub.subscribe(RealtimeAudience(1, True, 4)) as other_location,
    ):
        delivered = hub.dispatch(message(location_ids=(3,)))

        assert delivered == 2
        assert staff.queue.qsize() == 1
        assert cleaning.queue.qsize() == 1
        assert other_hotel.queue.empty()
        assert other_location.queue.empty()


def test_a_subscription_is_removed_when_its_connection_ends() -> None:
    hub = EventHub()
    with hub.subscribe(RealtimeAudience(1)):
        assert hub.subscriber_count == 1

    assert hub.subscriber_count == 0
    assert hub.dispatch(message()) == 0


def test_a_slow_subscriber_loses_the_oldest_events_not_the_newest() -> None:
    hub = EventHub()
    with hub.subscribe(RealtimeAudience(1)) as subscription:
        capacity = subscription.queue.maxsize
        for number in range(capacity + 5):
            hub.dispatch(message(message_id=f"m{number}"))

        first = subscription.queue.get_nowait()
        assert first is not None
        assert first.id == "m5"
        assert subscription.queue.qsize() == capacity - 1


# --- Stream ---


async def collect(stream, limit: int) -> list[str]:
    chunks: list[str] = []
    async for chunk in stream:
        chunks.append(chunk)
        if len(chunks) == limit:
            break
    return chunks


async def test_the_stream_sends_a_heartbeat_while_nothing_happens() -> None:
    stream = stream_events(EventHub(), RealtimeAudience(1), 0.02, max_duration=5)

    chunks = await asyncio.wait_for(collect(stream, 3), timeout=2)
    await stream.aclose()

    assert chunks == [CONNECTED_COMMENT, HEARTBEAT_COMMENT, HEARTBEAT_COMMENT]
    assert HEARTBEAT_COMMENT == ": ping\n\n"


async def test_the_stream_delivers_events_with_id_and_event_name() -> None:
    hub = EventHub()
    stream = stream_events(hub, RealtimeAudience(1), 5, max_duration=5)
    assert await anext(stream) == CONNECTED_COMMENT

    hub.dispatch(message(message_id="evt-1"))
    hub.dispatch(message(hotel_id=2, message_id="evt-other"))
    chunk = await asyncio.wait_for(anext(stream), timeout=2)
    await stream.aclose()

    lines = chunk.splitlines()
    assert lines[0] == "id: evt-1"
    assert lines[1] == "event: room.status_changed"
    assert lines[2].startswith("data: ")
    assert json.loads(lines[2].removeprefix("data: "))["entity_id"] == 7
    assert chunk.endswith("\n\n")
    assert chunk == format_server_sent_event(message(message_id="evt-1"))


async def test_the_stream_ends_when_the_access_token_expires() -> None:
    stream = stream_events(EventHub(), RealtimeAudience(1), 0.05, max_duration=0.12)

    chunks = await asyncio.wait_for(collect(stream, 100), timeout=2)

    assert chunks[0] == CONNECTED_COMMENT
    assert len(chunks) < 100


async def test_the_stream_ends_at_once_when_the_token_is_already_expired() -> None:
    stream = stream_events(EventHub(), RealtimeAudience(1), 5, max_duration=0)

    assert await asyncio.wait_for(collect(stream, 100), timeout=2) == [CONNECTED_COMMENT]


async def test_the_stream_ends_when_the_hub_ends_the_streams() -> None:
    hub = EventHub()
    stream = stream_events(hub, RealtimeAudience(1), 5, max_duration=5)
    await anext(stream)

    hub.end_all_streams()

    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(stream), timeout=2)
    assert hub.subscriber_count == 0


async def test_closing_the_stream_removes_the_subscription() -> None:
    hub = EventHub()
    stream = stream_events(hub, RealtimeAudience(1), 5, max_duration=5)
    await anext(stream)
    assert hub.subscriber_count == 1

    await stream.aclose()

    assert hub.subscriber_count == 0


def test_realtime_event_for_a_room_status_uses_the_status_value() -> None:
    assert RealtimeEvent.room_status_changed(1, 2, RoomStatus.OCCUPIED).status == "occupied"
