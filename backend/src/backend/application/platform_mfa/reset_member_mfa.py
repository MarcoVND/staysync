from backend.application.platform_mfa.mfa_audit import mfa_change_entry
from backend.application.sessions import RevokeAllSessions
from backend.domain.errors import ConflictError, ResourceNotFoundError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import PlatformAuditLog, PlatformUserRepository


class ResetMemberMfa:
    """A super admin erases the second factor of a member who lost their phone.

    It closes the member's sessions. A super admin will have to set the factor up on the next login.
    """

    def __init__(
        self,
        users: PlatformUserRepository,
        revoke_all_sessions: RevokeAllSessions,
        audit_log: PlatformAuditLog,
    ) -> None:
        self._users = users
        self._revoke_all_sessions = revoke_all_sessions
        self._audit_log = audit_log

    async def execute(self, actor: PlatformUser, member_id: int, ip_address: str | None) -> None:
        if member_id == actor.id:
            raise ConflictError(
                "cannot_reset_own_mfa", "No puedes restablecer tu propio segundo factor"
            )
        member = await self._users.get_by_id(member_id)
        if member is None:
            raise ResourceNotFoundError("platform_user")
        if not member.mfa_enabled:
            raise ConflictError("mfa_not_enabled", "Este miembro no tiene un segundo factor activo")

        await self._users.disable_mfa(member.id)
        await self._revoke_all_sessions.execute(member.id)
        await self._audit_log.record(
            mfa_change_entry("mfa_reset", actor.id, member.id, enabled=False, ip_address=ip_address)
        )
