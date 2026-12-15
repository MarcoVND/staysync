from backend.application.shared.require_found import require_found
from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import UserAlreadyActiveError
from backend.domain.ports import AuditLog, UserRepository


class ResendInvitation:
    """Sends a new setup link to a user who has no password yet; the previous links stop working."""

    def __init__(
        self, users: UserRepository, invitation: AccountSetupInvitation, audit_log: AuditLog
    ) -> None:
        self._users = users
        self._invitation = invitation
        self._audit_log = audit_log

    async def execute(self, user_id: int, actor: AuditActor, ip_address: str | None = None) -> None:
        # A user of another hotel is hidden by row-level security: it answers 404 like a missing one.
        user = require_found("user", await self._users.get_by_id(user_id))
        if not user.pending_activation:
            raise UserAlreadyActiveError

        expires_at = await self._invitation.send(user)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="invitation_resent",
                entity_type="user",
                entity_id=user.id,
                new_values={"invitation_expires_at": expires_at},
                ip_address=ip_address,
            )
        )
