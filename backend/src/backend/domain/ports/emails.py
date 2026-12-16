from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime

from backend.domain.emails import (
    EmailLogEntry,
    EmailTemplateSpec,
    NewEmail,
    OutgoingEmail,
    QueuedEmail,
    RenderedEmail,
    TemplateData,
)
from backend.domain.hotels import ActiveHotel
from backend.domain.ports.repositories import HotelProfileReader
from backend.domain.reservations import ReservationEmailContext


class EmailQueue(ABC):
    @abstractmethod
    async def enqueue(self, email: NewEmail) -> int:
        """Insert the email as `queued` for the hotel of the tenant context; returns its id.

        It uses the transaction of the caller: if that transaction rolls back, the email is dropped.
        """


class EmailLogReader(ABC):
    """The emails tied to a reservation of the hotel in the tenant context."""

    @abstractmethod
    async def list_by_reservation(self, reservation_id: int) -> list[EmailLogEntry] | None:
        """The newest first; None if the reservation does not exist (or belongs to another hotel)."""


class ReservationEmailContextReader(ABC):
    @abstractmethod
    async def get(self, reservation_id: int) -> ReservationEmailContext | None:
        """Guest, active rooms and account of the reservation, as the current transaction sees them."""


class EmailOutbox(ABC):
    """What the worker does with the queue of the hotel in the tenant context."""

    @abstractmethod
    async def claim_due(self, now: datetime, limit: int) -> list[QueuedEmail]:
        """Queued emails whose time has come, locked so that no other worker takes them."""

    @abstractmethod
    async def record_sent(
        self, email: QueuedEmail, provider_message_id: str, sent_at: datetime
    ) -> None:
        """Mark as sent and remove the secret variables from the stored data."""

    @abstractmethod
    async def record_retry(
        self, email: QueuedEmail, error_message: str, next_attempt_at: datetime
    ) -> None:
        """Keep it queued with one more retry used, to be tried again at `next_attempt_at`."""

    @abstractmethod
    async def record_failed(self, email: QueuedEmail, error_message: str) -> None:
        """Mark as failed for good and remove the secret variables from the stored data."""


class ActiveHotelDirectory(ABC):
    @abstractmethod
    async def list_active(self) -> list[ActiveHotel]:
        """Hotels in trial or active status (no tenant context needed)."""


@dataclass(frozen=True, slots=True)
class HotelEmailScope:
    """One transaction with the tenant context of a single hotel."""

    outbox: EmailOutbox
    hotels: HotelProfileReader


class HotelEmailScopeFactory(ABC):
    @abstractmethod
    def open(self, hotel_id: int) -> AbstractAsyncContextManager[HotelEmailScope]:
        """Begin a transaction for the hotel; commit on exit, roll back if the block raises."""


class EmailSender(ABC):
    @abstractmethod
    async def send(self, email: OutgoingEmail) -> str:
        """Hand the message to the provider and return the provider's message id.

        Raises TransientEmailError (try again later) or PermanentEmailError (do not retry).
        """


class EmailRenderer(ABC):
    @abstractmethod
    def render(
        self, template: EmailTemplateSpec, brand_name: str, data: TemplateData
    ) -> RenderedEmail:
        """Subject, HTML and plain text; `brand_name` is the hotel (or StaySync) in header and footer.

        Raises EmailRenderError if the template fails.
        """
