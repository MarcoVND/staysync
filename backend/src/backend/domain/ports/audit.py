from abc import ABC, abstractmethod

from backend.domain.audit import AuditEntry
from backend.domain.users import UserModification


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


class UserAuditTrail(ABC):
    @abstractmethod
    async def last_modification(self, user_id: int) -> UserModification | None:
        """Latest change (`USER_MODIFICATION_ACTIONS`) made to the user, or None if never modified.

        The creation and the resent invitations are not modifications.
        """
