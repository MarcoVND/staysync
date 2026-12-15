from dataclasses import replace

from backend.application.shared.require_found import require_found
from backend.application.users.user_detail_loader import UserDetailLoader
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.ports import AuditLog, UserRepository
from backend.domain.users import UserDetail


class ReactivateUser:
    """Gives a deactivated user their access back (HU-05). Their sessions stay closed: they log in again.

    Reactivating an active user is idempotent (no write, no audit entry). A user who never defined
    a password has no valid link left (deactivating invalidated it): the manager resends the invitation.
    """

    def __init__(
        self,
        users: UserRepository,
        audit_log: AuditLog,
        detail_loader: UserDetailLoader,
    ) -> None:
        self._users = users
        self._audit_log = audit_log
        self._detail_loader = detail_loader

    async def execute(
        self, user_id: int, actor: AuditActor, ip_address: str | None = None
    ) -> UserDetail:
        user = require_found("user", await self._users.get_by_id(user_id))
        if user.is_active:
            return await self._detail_loader.load(user)

        await self._users.set_active(user.id, True)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="user_reactivated",
                entity_type="user",
                entity_id=user.id,
                old_values={"is_active": False},
                new_values={"is_active": True},
                ip_address=ip_address,
            )
        )
        return await self._detail_loader.load(replace(user, is_active=True))
