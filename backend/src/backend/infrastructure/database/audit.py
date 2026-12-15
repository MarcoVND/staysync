from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.audit import AuditEntry
from backend.domain.ports import AuditLog, PlatformAuditLog
from backend.infrastructure.database.models import AuditLogModel, PlatformAuditLogModel


class SqlAlchemyAuditLog(AuditLog):
    """Writes `audit_logs` in the session (transaction) of the operation. `hotel_id` is the column default."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, entry: AuditEntry) -> None:
        if entry.entity_id is None:
            raise ValueError("A hotel audit entry needs the id of the affected record.")
        await self._session.execute(
            insert(AuditLogModel).values(
                user_id=entry.actor.user_id,
                platform_user_id=entry.actor.platform_user_id,
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                old_values=entry.old_values,
                new_values=entry.new_values,
                ip_address=entry.ip_address,
            )
        )


class SqlAlchemyPlatformAuditLog(PlatformAuditLog):
    """Writes `platform_audit_logs` in the session (transaction) of the operation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, entry: AuditEntry, hotel_id: int | None = None) -> None:
        if entry.actor.user_id is not None:
            raise ValueError(
                "The platform log only accepts platform members or the system as actors."
            )
        await self._session.execute(
            insert(PlatformAuditLogModel).values(
                platform_user_id=entry.actor.platform_user_id,
                hotel_id=hotel_id,
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                old_values=entry.old_values,
                new_values=entry.new_values,
                ip_address=entry.ip_address,
            )
        )
