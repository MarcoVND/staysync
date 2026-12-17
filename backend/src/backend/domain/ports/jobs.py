from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from backend.domain.ports.audit import AuditLog
from backend.domain.ports.repositories import ReservationRepository


@dataclass(frozen=True, slots=True)
class HotelReservationScope:
    """One transaction with the tenant context of a single hotel, for the scheduled jobs on reservations."""

    reservations: ReservationRepository
    audit_log: AuditLog


class HotelReservationScopeFactory(ABC):
    @abstractmethod
    def open(self, hotel_id: int) -> AbstractAsyncContextManager[HotelReservationScope]:
        """Begin a transaction for the hotel; commit on exit, roll back if the block raises."""
