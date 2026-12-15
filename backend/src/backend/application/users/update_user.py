from dataclasses import dataclass

from backend.application.sessions import RevokeAllSessions
from backend.application.shared.require_found import require_found
from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.application.users.user_detail_loader import UserDetailLoader
from backend.application.users.user_field_rules import UserFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import (
    CannotChangeOwnRoleError,
    EmailAlreadyRegisteredError,
    EmailUnavailableError,
)
from backend.domain.ports import AuditLog, AuthTokenRepository, Clock, UserRepository
from backend.domain.users import (
    UNSET,
    Unset,
    User,
    UserDetail,
    UserRole,
    UserUpdate,
    normalize_email,
)


@dataclass(frozen=True, slots=True)
class UpdateUserCommand:
    """A partial update: a field left as `UNSET` keeps its value (`location_id=None` clears it)."""

    user_id: int
    actor: AuditActor
    full_name: str | Unset = UNSET
    email: str | Unset = UNSET
    role: UserRole | Unset = UNSET
    location_id: int | None | Unset = UNSET
    ip_address: str | None = None


class UpdateUser:
    """Edits the name, email, role and location of a hotel user (HU-04), in the transaction of the request.

    The fields follow the same rules as the creation (`UserFieldRules`). Moving a user away from
    housekeeping clears their location; moving them to housekeeping requires one.

    - Nothing changes: no write, no audit entry.
    - The email changes: it must be free in all StaySync, the unused links of the user stop working
      and, if the user has not defined a password yet, the invitation goes to the new address.
    - The role changes: every session of the user is closed, so they come back with the new
      permissions. A user cannot change their own role (they could lock themselves out).
    - One audit entry `user_updated` stores only the fields that changed.
    """

    def __init__(
        self,
        users: UserRepository,
        rules: UserFieldRules,
        tokens: AuthTokenRepository,
        invitation: AccountSetupInvitation,
        revoke_all_sessions: RevokeAllSessions,
        audit_log: AuditLog,
        detail_loader: UserDetailLoader,
        clock: Clock,
    ) -> None:
        self._users = users
        self._rules = rules
        self._tokens = tokens
        self._invitation = invitation
        self._revoke_all_sessions = revoke_all_sessions
        self._audit_log = audit_log
        self._detail_loader = detail_loader
        self._clock = clock

    async def execute(self, command: UpdateUserCommand) -> UserDetail:
        current = require_found("user", await self._users.get_by_id(command.user_id))
        target = await self._target_values(current, command)
        before = current.editable_values()
        if target == before:
            return await self._detail_loader.load(current)

        email_changed = target.email != before.email
        if email_changed:
            await self._rules.ensure_email_is_free(target.email)
        try:
            updated = await self._users.update(current.id, target)
        except EmailAlreadyRegisteredError:  # lost the race against the unique index
            raise EmailUnavailableError from None

        if target.role is not before.role:
            await self._revoke_all_sessions.execute(current.id)
        if email_changed:
            await self._tokens.mark_all_unused_as_used(current.id, self._clock.now())
            if updated.pending_activation and updated.is_active:
                await self._invitation.send(updated)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="user_updated",
                entity_type="user",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return await self._detail_loader.load(updated)

    async def _target_values(self, current: User, command: UpdateUserCommand) -> UserUpdate:
        full_name = (
            current.full_name if isinstance(command.full_name, Unset) else command.full_name.strip()
        )
        email = (
            current.email if isinstance(command.email, Unset) else normalize_email(command.email)
        )
        role = current.role if isinstance(command.role, Unset) else command.role
        if role is not current.role and command.actor.user_id == current.id:
            raise CannotChangeOwnRoleError
        self._rules.validate_name_and_email(full_name, email)
        location_id = await self._target_location_id(current, role, command.location_id)
        return UserUpdate(full_name, email, role, location_id)

    async def _target_location_id(
        self, current: User, role: UserRole, requested: int | None | Unset
    ) -> int | None:
        if role is not UserRole.HOUSEKEEPING:
            # Rejects a location sent along; a user who leaves housekeeping loses theirs.
            await self._rules.resolve_location(
                role, None if isinstance(requested, Unset) else requested
            )
            return None
        wanted = current.location_id if isinstance(requested, Unset) else requested
        if role is current.role and wanted == current.location_id:
            return (
                wanted  # unchanged, so it is not checked again: the location may have closed since
            )
        location = await self._rules.resolve_location(role, wanted)
        return location.id if location else None
