"""What the StaySync admin panel knows about a client hotel (HU-39).

The panel sees the hotel record, its managers and its platform log entries. Never reservations,
guests or payments: those are only reachable through the support mode (HU-42).
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.domain.enums import HotelStatus

MAX_HOTEL_NAME_LENGTH = 120  # column `hotels.name`
MAX_HOTEL_CONTACT_EMAIL_LENGTH = 160  # column `hotels.contact_email`
MAX_HOTEL_CONTACT_PHONE_LENGTH = 30  # column `hotels.contact_phone`
MAX_HOTEL_SEARCH_LENGTH = 120
HOTEL_HISTORY_LIMIT = 50
# A new hotel starts on trial or active; suspending and cancelling come later (HU-40).
INITIAL_HOTEL_STATUSES = (HotelStatus.TRIAL, HotelStatus.ACTIVE)


@dataclass(frozen=True, slots=True)
class HotelFilters:
    """`search` matches part of the name or of the identifier (slug), ignoring case."""

    search: str | None = None
    status: HotelStatus | None = None


@dataclass(frozen=True, slots=True)
class HotelContact:
    """The fields of a hotel the panel may edit. The slug never changes after the hotel is created."""

    name: str
    contact_email: str | None
    contact_phone: str | None

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "name": self.name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
        }


@dataclass(frozen=True, slots=True)
class HotelRecord:
    id: int
    name: str
    slug: str
    status: HotelStatus
    contact_email: str | None
    contact_phone: str | None
    created_at: datetime

    @property
    def contact(self) -> HotelContact:
        return HotelContact(self.name, self.contact_email, self.contact_phone)


@dataclass(frozen=True, slots=True)
class HotelManager:
    """A manager of the hotel as the panel shows it: whether they set a password, never its hash."""

    id: int
    full_name: str
    email: str
    is_active: bool
    last_login_at: datetime | None
    has_password: bool


@dataclass(frozen=True, slots=True)
class PlatformLogRecord:
    """One entry of `platform_audit_logs`. `actor_name` is None for automatic actions."""

    id: int
    action: str
    entity_type: str
    entity_id: int | None
    actor_name: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class HotelDetail:
    hotel: HotelRecord
    managers: tuple[HotelManager, ...]
    history: tuple[PlatformLogRecord, ...]
