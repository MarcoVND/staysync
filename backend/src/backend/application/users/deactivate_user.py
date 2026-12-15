from dataclasses import replace

from backend.application.sessions import RevokeAllSessions
from backend.application.shared.require_found import require_found
from backend.application.users.user_detail_loader import UserDetailLoader
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import CannotDeactivateSelfError
from backend.domain.ports import AuditLog, AuthTokenRepository, Clock, UserRepository
from backend.domain.users import UserDetail


class DeactivateUser:
    """Removes the access of a user without deleting anything (HU-05).

    In one transaction: `is_active = false`, every session closed (each request validates its
    session, so the effect is immediate), every unused link invalidated and the audit entry
    `user_deactivated`. Reservations, payments and cash cuts keep pointing at the user.

    A user cannot deactivate themselves. Deactivating an inactive user is idempotent: it answers
    the user as is, with no write and no audit entry.
    """

    def __init__(
        self,
        users: UserRepository,
        tokens: AuthTokenRepository,
        revoke_all_sessions: RevokeAllSessions,
        audit_log: AuditLog,
        detail_loader: UserDetailLoader,
        clock: Clock,
    ) -> None:
        self._users = users
        self._tokens = tokens
        self._revoke_all_sessions = revoke_all_sessions
        self._audit_log = audit_log
        self._detail_loader = detail_loader
        self._clock = clock

    async def execute(
        self, user_id: int, actor: AuditActor, ip_address: str | None = None
    ) -> UserDetail:
        user = require_found("user", await self._users.get_by_id(user_id))
        if actor.user_id == user.id:
            raise CannotDeactivateSelfError
        if not user.is_active:
            return await self._detail_loader.load(user)

        await self._users.set_active(user.id, False)
        await self._revoke_all_sessions.execute(user.id)
        await self._tokens.mark_all_unused_as_used(user.id, self._clock.now())
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="user_deactivated",
                entity_type="user",
                entity_id=user.id,
                old_values={"is_active": True},
                new_values={"is_active": False},
                ip_address=ip_address,
            )
        )
        return await self._detail_loader.load(replace(user, is_active=False))
