from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.domain.audit import AuditEntry
from backend.domain.ports import AuditLog, PlatformAuditLog, UserAuditTrail
from backend.domain.users import USER_MODIFICATION_ACTIONS, UserModification
from backend.infrastructure.database.models import AuditLogModel, PlatformAuditLogModel, UserModel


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


class SqlAlchemyUserAuditTrail(UserAuditTrail):
    """Reads `audit_logs` of the hotel in the tenant context (row-level security does the filtering)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def last_modification(self, user_id: int) -> UserModification | None:
        row = (
            await self._session.execute(
                select(AuditLogModel.user_id, UserModel.full_name, AuditLogModel.created_at)
                .outerjoin(UserModel, UserModel.id == AuditLogModel.user_id)
                .where(
                    AuditLogModel.entity_type == "user",
                    AuditLogModel.entity_id == user_id,
                    AuditLogModel.action.in_(USER_MODIFICATION_ACTIONS),
                )
                .order_by(AuditLogModel.id.desc())
                .limit(1)
            )
        ).one_or_none()
        if row is None:
            return None
        return UserModification(
            modified_by_id=row.user_id, modified_by_name=row.full_name, modified_at=row.created_at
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
