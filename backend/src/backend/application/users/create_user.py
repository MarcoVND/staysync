from dataclasses import dataclass, replace

from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.application.users.user_field_rules import UserFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import EmailAlreadyRegisteredError, EmailUnavailableError
from backend.domain.ports import AuditLog, UserRepository
from backend.domain.users import NewUser, User, UserRole, normalize_email


@dataclass(frozen=True, slots=True)
class CreateUserCommand:
    full_name: str
    email: str
    role: UserRole
    location_id: int | None
    actor: AuditActor
    ip_address: str | None = None


class CreateUser:
    """Creates a hotel user without a password and invites them to define it.

    Everything runs in the transaction of the request: the user, the setup token, the email in the
    queue and the audit entry are saved together or none is.

    The rules of the fields (`UserFieldRules`) are the same as when the user is edited.
    """

    def __init__(
        self,
        users: UserRepository,
        rules: UserFieldRules,
        invitation: AccountSetupInvitation,
        audit_log: AuditLog,
    ) -> None:
        self._users = users
        self._rules = rules
        self._invitation = invitation
        self._audit_log = audit_log

    async def execute(self, command: CreateUserCommand) -> User:
        full_name = command.full_name.strip()
        email = normalize_email(command.email)
        self._rules.validate_name_and_email(full_name, email)
        location = await self._rules.resolve_location(command.role, command.location_id)
        await self._rules.ensure_email_is_free(email)

        try:
            created = await self._users.add(
                NewUser(
                    full_name=full_name,
                    email=email,
                    password_hash=None,
                    role=command.role,
                    location_id=location.id if location else None,
                )
            )
        except EmailAlreadyRegisteredError:  # lost the race against the unique index
            raise EmailUnavailableError from None
        user = replace(created, location_name=location.name if location else None)

        await self._invitation.send(user)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="user_created",
                entity_type="user",
                entity_id=user.id,
                new_values={
                    "full_name": user.full_name,
                    "email": user.email,
                    "role": user.role,
                    "location_id": user.location_id,
                    "is_active": user.is_active,
                },
                ip_address=command.ip_address,
            )
        )
        return user
