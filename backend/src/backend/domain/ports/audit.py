from abc import ABC, abstractmethod

from backend.domain.audit import AuditEntry


class AuditLog(ABC):
    @abstractmethod
    async def record(self, entry: AuditEntry) -> None:
        """Append an entry to the audit log of the hotel in the tenant context.

        It uses the transaction of the operation: if that transaction fails, nothing is recorded.
        """


class PlatformAuditLog(ABC):
    @abstractmethod
    async def record(self, entry: AuditEntry, hotel_id: int | None = None) -> None:
        """Append an entry to the StaySync panel log (`hotel_id`: the affected hotel, if any).

        It uses the transaction of the operation: if that transaction fails, nothing is recorded.
        """
