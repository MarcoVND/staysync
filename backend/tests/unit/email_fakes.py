"""In-memory stand-ins of the email ports, shared by the unit tests."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from backend.domain.emails import OutgoingEmail, QueuedEmail
from backend.domain.enums import EmailType, HotelStatus
from backend.domain.hotels import ActiveHotel, HotelProfile
from backend.domain.ports import (
    ActiveHotelDirectory,
    EmailOutbox,
    EmailSender,
    HotelEmailScope,
    HotelEmailScopeFactory,
    HotelProfileReader,
)

SAMPLE_DATA_FOR_PASSWORD_CHANGED = {"full_name": "Ana López", "changed_at": "15 de diciembre"}


@dataclass
class StoredEmail:
    queued: QueuedEmail
    status: str = "queued"
    next_attempt_at: datetime | None = None
    error_message: str | None = None
    provider_message_id: str | None = None
    sent_at: datetime | None = None
    template_data: dict[str, Any] = field(default_factory=dict)


class FakeEmailSender(EmailSender):
    """Succeeds unless `outcomes` has something to raise for the next calls (consumed in order)."""

    def __init__(self, outcomes: list[Exception | None] | None = None) -> None:
        self.outcomes = outcomes or []
        self.sent: list[OutgoingEmail] = []

    async def send(self, email: OutgoingEmail) -> str:
        self.sent.append(email)
        outcome = self.outcomes.pop(0) if self.outcomes else None
        if outcome is not None:
            raise outcome
        return f"provider-{len(self.sent)}"


class InMemoryOutbox(EmailOutbox):
    def __init__(self) -> None:
        self.rows: dict[int, StoredEmail] = {}

    def add(
        self,
        email_id: int,
        hotel_id: int,
        email_type: EmailType = EmailType.PASSWORD_CHANGED,
        template_data: dict[str, Any] | None = None,
        attempt_count: int = 0,
    ) -> StoredEmail:
        data = template_data or SAMPLE_DATA_FOR_PASSWORD_CHANGED
        queued = QueuedEmail(email_id, hotel_id, email_type, "ana@example.com", data, attempt_count)
        self.rows[email_id] = StoredEmail(queued, template_data=dict(data))
        return self.rows[email_id]

    async def claim_due(self, now: datetime, limit: int) -> list[QueuedEmail]:
        due = [
            row.queued
            for row in self.rows.values()
            if row.status == "queued"
            and (row.next_attempt_at is None or row.next_attempt_at <= now)
        ]
        return due[:limit]

    async def record_sent(
        self, email: QueuedEmail, provider_message_id: str, sent_at: datetime
    ) -> None:
        row = self.rows[email.id]
        row.status, row.provider_message_id, row.sent_at = "sent", provider_message_id, sent_at
        row.template_data = email.data_without_secrets()

    async def record_retry(
        self, email: QueuedEmail, error_message: str, next_attempt_at: datetime
    ) -> None:
        row = self.rows[email.id]
        row.next_attempt_at, row.error_message = next_attempt_at, error_message
        row.queued = QueuedEmail(
            email.id,
            email.hotel_id,
            email.email_type,
            email.recipient_email,
            email.template_data,
            email.attempt_count + 1,
        )

    async def record_failed(self, email: QueuedEmail, error_message: str) -> None:
        row = self.rows[email.id]
        row.status, row.error_message = "failed", error_message
        row.template_data = email.data_without_secrets()


class FixedProfileReader(HotelProfileReader):
    def __init__(self, profile: HotelProfile | None) -> None:
        self._profile = profile

    async def get_current(self) -> HotelProfile | None:
        return self._profile


class InMemoryHotels(ActiveHotelDirectory, HotelEmailScopeFactory):
    """Active hotels and one outbox per hotel; `broken_hotels` raise when their scope is opened."""

    def __init__(self) -> None:
        self.names: dict[int, str] = {}
        self.outboxes: dict[int, InMemoryOutbox] = {}
        self.broken_hotels: set[int] = set()
        self.opened: list[int] = []

    def add_hotel(self, hotel_id: int, name: str) -> InMemoryOutbox:
        self.names[hotel_id] = name
        self.outboxes[hotel_id] = InMemoryOutbox()
        return self.outboxes[hotel_id]

    async def list_active(self) -> list[ActiveHotel]:
        return [ActiveHotel(hotel_id, "America/Mexico_City") for hotel_id in self.names]

    @asynccontextmanager
    async def open(self, hotel_id: int) -> AsyncIterator[HotelEmailScope]:
        self.opened.append(hotel_id)
        if hotel_id in self.broken_hotels:
            raise RuntimeError(f"hotel {hotel_id} is broken")
        profile = HotelProfile(
            hotel_id, self.names[hotel_id], "America/Mexico_City", HotelStatus.ACTIVE
        )
        yield HotelEmailScope(self.outboxes[hotel_id], FixedProfileReader(profile))
