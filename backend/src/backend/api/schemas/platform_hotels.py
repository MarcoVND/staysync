from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from backend.domain.enums import HotelStatus
from backend.domain.hotels import (
    MAX_HOTEL_CONTACT_EMAIL_LENGTH,
    MAX_HOTEL_CONTACT_PHONE_LENGTH,
    MAX_HOTEL_NAME_LENGTH,
    MAX_STATUS_REASON_LENGTH,
    HotelDetail,
    HotelManager,
    HotelRecord,
    PlatformLogRecord,
)
from backend.domain.pagination import Page
from backend.domain.unset import UNSET, Unset

# Generous bounds: the use case gives the precise message in Spanish; these only stop huge inputs.
_INPUT_SLACK = 40


class PlatformHotelResponse(BaseModel):
    id: int
    name: str
    slug: str
    status: HotelStatus
    contact_email: str | None
    contact_phone: str | None
    created_at: datetime

    @classmethod
    def from_record(cls, hotel: HotelRecord) -> PlatformHotelResponse:
        return cls(
            id=hotel.id,
            name=hotel.name,
            slug=hotel.slug,
            status=hotel.status,
            contact_email=hotel.contact_email,
            contact_phone=hotel.contact_phone,
            created_at=hotel.created_at,
        )


class PlatformHotelPageResponse(BaseModel):
    items: list[PlatformHotelResponse]
    total: int
    page: int
    page_size: int

    @classmethod
    def from_page(cls, page: Page[HotelRecord]) -> PlatformHotelPageResponse:
        return cls(
            items=[PlatformHotelResponse.from_record(hotel) for hotel in page.items],
            total=page.total,
            page=page.page,
            page_size=page.page_size,
        )


class HotelManagerResponse(BaseModel):
    """Whether the manager set a password; never its hash."""

    id: int
    full_name: str
    email: str
    is_active: bool
    last_login_at: datetime | None
    has_password: bool

    @classmethod
    def from_manager(cls, manager: HotelManager) -> HotelManagerResponse:
        return cls(
            id=manager.id,
            full_name=manager.full_name,
            email=manager.email,
            is_active=manager.is_active,
            last_login_at=manager.last_login_at,
            has_password=manager.has_password,
        )


class PlatformLogEntryResponse(BaseModel):
    id: int
    action: str
    entity_type: str
    entity_id: int | None
    actor_name: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    created_at: datetime

    @classmethod
    def from_record(cls, entry: PlatformLogRecord) -> PlatformLogEntryResponse:
        return cls(
            id=entry.id,
            action=entry.action,
            entity_type=entry.entity_type,
            entity_id=entry.entity_id,
            actor_name=entry.actor_name,
            old_values=entry.old_values,
            new_values=entry.new_values,
            created_at=entry.created_at,
        )


class PlatformHotelDetailResponse(PlatformHotelResponse):
    managers: list[HotelManagerResponse]
    history: list[PlatformLogEntryResponse]

    @classmethod
    def from_detail(cls, detail: HotelDetail) -> PlatformHotelDetailResponse:
        return cls(
            **PlatformHotelResponse.from_record(detail.hotel).model_dump(),
            managers=[HotelManagerResponse.from_manager(manager) for manager in detail.managers],
            history=[PlatformLogEntryResponse.from_record(entry) for entry in detail.history],
        )


class UpdatePlatformHotelRequest(BaseModel):
    """Only the name and the contact: the identifier (slug) does not change after the hotel is created."""

    name: str | None = Field(default=None, max_length=MAX_HOTEL_NAME_LENGTH + _INPUT_SLACK)
    contact_email: str | None = Field(
        default=None, max_length=MAX_HOTEL_CONTACT_EMAIL_LENGTH + _INPUT_SLACK
    )
    contact_phone: str | None = Field(
        default=None, max_length=MAX_HOTEL_CONTACT_PHONE_LENGTH + _INPUT_SLACK
    )

    def sent_name(self) -> str | Unset:
        if "name" not in self.model_fields_set:
            return UNSET
        return self.name or ""  # a `null` name is an empty one: the use case asks to write it

    def sent_contact(self, field: str) -> str | None | Unset:
        """A contact field the client sent; `null` or empty clears it."""
        return getattr(self, field) if field in self.model_fields_set else UNSET


class CreatePlatformHotelRequest(BaseModel):
    """A new client hotel and its first manager (HU-38). The use case gives each field its message."""

    name: str = Field(max_length=MAX_HOTEL_NAME_LENGTH + _INPUT_SLACK)
    slug: str = Field(max_length=100)
    timezone: str = Field(max_length=100)
    status: HotelStatus = HotelStatus.TRIAL
    contact_email: str | None = Field(
        default=None, max_length=MAX_HOTEL_CONTACT_EMAIL_LENGTH + _INPUT_SLACK
    )
    contact_phone: str | None = Field(
        default=None, max_length=MAX_HOTEL_CONTACT_PHONE_LENGTH + _INPUT_SLACK
    )
    manager_full_name: str = Field(max_length=200)
    manager_email: str = Field(max_length=200)


class HotelStatusChangeRequest(BaseModel):
    """Suspend or reactivate: the reason goes to the platform log (required to suspend)."""

    reason: str | None = Field(default=None, max_length=MAX_STATUS_REASON_LENGTH + _INPUT_SLACK)


class CancelHotelRequest(HotelStatusChangeRequest):
    """Cancelling also asks to type the hotel's slug as confirmation."""

    confirmation: str | None = Field(default=None, max_length=100)


class InviteManagerRequest(BaseModel):
    """Another manager for the hotel (HU-41): same rules as a user created by a manager (HU-03)."""

    full_name: str = Field(max_length=200)
    email: str = Field(max_length=200)
