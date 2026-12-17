from abc import ABC, abstractmethod
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from backend.domain.hotels import ActiveHotel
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


class ActiveHotelDirectory(ABC):
    @abstractmethod
    async def list_active(self) -> list[ActiveHotel]:
        """Hotels in trial or active status, never suspended or cancelled (no tenant context needed)."""


class LeadershipLock(ABC):
    """Lets exactly one process at a time run the scheduled tasks (TEC-10)."""

    @abstractmethod
    async def try_acquire(self) -> bool:
        """Take the lock without waiting; True if this process holds it afterwards (also when it already did)."""

    @abstractmethod
    async def is_held(self) -> bool:
        """Whether this process still holds the lock; False once the connection that holds it is lost."""

    @abstractmethod
    async def release(self) -> None:
        """Give the lock up so another process can take over; harmless if it is not held."""


class JobScheduler(ABC):
    """Runs the registered tasks on their schedule, but only while it is resumed."""

    @abstractmethod
    def start(self) -> None:
        """Start paused: nothing runs until `resume`."""

    @abstractmethod
    def resume(self) -> None: ...

    @abstractmethod
    def pause(self) -> None:
        """Stop launching tasks; the ones already running finish."""

    @abstractmethod
    async def shutdown(self) -> None:
        """Stop for good, waiting for the running tasks."""
