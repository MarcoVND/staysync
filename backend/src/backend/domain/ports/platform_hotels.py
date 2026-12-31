"""Ports of the hotels section of the StaySync admin panel (HU-39)."""

from abc import ABC, abstractmethod

from backend.domain.enums import HotelStatus
from backend.domain.hotels import (
    HotelContact,
    HotelFilters,
    HotelManager,
    HotelRecord,
    PlatformLogRecord,
)
from backend.domain.pagination import Page, PageRequest


class PlatformHotelRepository(ABC):
    """`hotels` seen by the panel: every hotel, without a hotel context."""

    @abstractmethod
    async def list_page(
        self, filters: HotelFilters, page_request: PageRequest
    ) -> Page[HotelRecord]:
        """Hotels ordered by name."""

    @abstractmethod
    async def get_by_id(self, hotel_id: int) -> HotelRecord | None: ...

    @abstractmethod
    async def lock(self, hotel_id: int) -> HotelRecord | None:
        """The hotel locked until the transaction ends (`FOR UPDATE`)."""

    @abstractmethod
    async def update_contact(self, hotel_id: int, contact: HotelContact) -> HotelRecord: ...

    @abstractmethod
    async def slug_exists(self, slug: str) -> bool: ...

    @abstractmethod
    async def set_status(self, hotel_id: int, status: HotelStatus) -> HotelRecord: ...

    @abstractmethod
    async def set_initial_values(
        self, hotel_id: int, status: HotelStatus, contact: HotelContact
    ) -> HotelRecord:
        """Right after `provision_hotel()`: the starting status and the contact of the new hotel."""


class HotelManagerDirectory(ABC):
    @abstractmethod
    async def managers_of(self, hotel_id: int) -> tuple[HotelManager, ...]:
        """The managers of the hotel, entering its context only for this read."""


class PlatformAuditHistory(ABC):
    @abstractmethod
    async def recent_for_hotel(self, hotel_id: int, limit: int) -> tuple[PlatformLogRecord, ...]:
        """The newest entries of `platform_audit_logs` about the hotel, newest first."""
