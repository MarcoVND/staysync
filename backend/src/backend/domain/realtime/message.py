"""The wire format of an event: one JSON object, the payload of the PostgreSQL NOTIFY and the `data`
of the server-sent event."""

import json
from dataclasses import dataclass, field, replace

from backend.domain.realtime.events import RealtimeEvent, RealtimeEventName

# PostgreSQL rejects a NOTIFY payload of 8000 bytes or more: stay well under it.
MAX_PAYLOAD_BYTES = 7900


class InvalidRealtimeMessageError(ValueError):
    """The text is not a message StaySync published."""


@dataclass(frozen=True, slots=True)
class RealtimeMessage:
    """An event with its unique `id` (the same on every API process that delivers it).

    `data` carries the minimum the screen may use (`status`, `room_id`); `truncated` is set when the
    payload had to be reduced to fit the limit: the screen refetches anyway. `user_id` is the recipient
    of a personal event: it only travels between the API processes (`for_client` takes it out).
    """

    id: str
    name: RealtimeEventName
    hotel_id: int
    entity_id: int
    location_ids: tuple[int, ...] = ()
    data: dict[str, str | int] = field(default_factory=dict)
    truncated: bool = False
    user_id: int | None = None

    @classmethod
    def from_event(cls, event: RealtimeEvent, message_id: str) -> RealtimeMessage:
        data: dict[str, str | int] = {}
        if event.status is not None:
            data["status"] = event.status
        if event.room_id is not None:
            data["room_id"] = event.room_id
        return cls(
            message_id,
            event.name,
            event.hotel_id,
            event.entity_id,
            event.location_ids,
            data,
            user_id=event.user_id,
        )

    def for_client(self) -> RealtimeMessage:
        """What the browser gets: without the recipient, which it does not need."""
        return replace(self, user_id=None)

    def to_json(self) -> str:
        """Compact JSON (UTF-8 bytes below `MAX_PAYLOAD_BYTES`).

        An oversized message (a reservation with a huge number of locations is not expected, but
        the limit is a hard one) loses its `data` and `location_ids`: it is still delivered to the
        staff, who refetch, and never to the cleaning staff, whose filter needs the locations.
        """
        encoded = self._encode()
        if len(encoded.encode()) < MAX_PAYLOAD_BYTES:
            return encoded
        # The recipient stays: without it a personal event would reach the whole hotel.
        return replace(self, location_ids=(), data={}, truncated=True)._encode()

    def _encode(self) -> str:
        payload: dict[str, object] = {
            "id": self.id,
            "type": self.name.value,
            "hotel_id": self.hotel_id,
            "location_ids": list(self.location_ids),
            "entity_id": self.entity_id,
            "data": self.data,
            "truncated": self.truncated,
        }
        if self.user_id is not None:
            payload["user_id"] = self.user_id
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> RealtimeMessage:
        try:
            raw = json.loads(text)
            return cls(
                id=str(raw["id"]),
                name=RealtimeEventName(raw["type"]),
                hotel_id=int(raw["hotel_id"]),
                entity_id=int(raw["entity_id"]),
                location_ids=tuple(int(location_id) for location_id in raw["location_ids"]),
                data=dict(raw["data"]),
                truncated=bool(raw.get("truncated", False)),
                user_id=int(raw["user_id"]) if "user_id" in raw else None,
            )
        except (ValueError, KeyError, TypeError) as error:
            raise InvalidRealtimeMessageError(str(error)) from error
