from backend.application.platform_auth import PLATFORM_USER_ENTITY
from backend.application.platform_passwords.platform_account_setup import IssuePlatformSetupLink
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import PlatformRole
from backend.domain.errors import (
    ConflictError,
    EmailAlreadyRegisteredError,
    InvalidEmailRecipientError,
)
from backend.domain.platform_users import NewPlatformUser, PlatformUser
from backend.domain.ports import PlatformAuditLog, PlatformUserRepository
from backend.domain.users import is_valid_email, normalize_email


class CreateSuperAdmin:
    """First super admin of the platform (console command). Returns the link to define the password.

    With `force` it also works when there is one already: it is the way back in if the only super
    admin lost the phone. The same email then gets a new link if it never defined its password.
    """

    def __init__(
        self,
        users: PlatformUserRepository,
        issue_setup_link: IssuePlatformSetupLink,
        audit_log: PlatformAuditLog,
    ) -> None:
        self._users = users
        self._issue_setup_link = issue_setup_link
        self._audit_log = audit_log

    async def execute(self, full_name: str, email: str, *, force: bool = False) -> str:
        normalized_email = normalize_email(email)
        if not is_valid_email(normalized_email):
            raise InvalidEmailRecipientError
        if not force and await self._users.has_active_super_admin():
            raise ConflictError("super_admin_exists", "Ya existe un super admin activo")

        existing = await self._users.get_by_email(normalized_email)
        if existing is not None:
            if not _is_pending_super_admin(existing):
                raise EmailAlreadyRegisteredError
            return await self._issue_setup_link.execute(existing.id)

        user = await self._users.add(
            NewPlatformUser(full_name.strip(), normalized_email, PlatformRole.SUPER_ADMIN)
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.system(),
                action="platform_user_created",
                entity_type=PLATFORM_USER_ENTITY,
                entity_id=user.id,
                new_values={"full_name": user.full_name, "email": user.email, "role": user.role},
            )
        )
        return await self._issue_setup_link.execute(user.id)


def _is_pending_super_admin(user: PlatformUser) -> bool:
    return user.role is PlatformRole.SUPER_ADMIN and user.is_active and user.password_hash is None
