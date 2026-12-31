from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.application.users.user_field_rules import UserFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import ConflictError, EmailAlreadyRegisteredError, FieldValidationError
from backend.domain.ports import AuditLog, TenantContext, UserRepository
from backend.domain.users import NewUser, User, UserRole, normalize_email

MANAGER_INVITED_ACTION = "manager_invited"
EMAIL_UNAVAILABLE_MESSAGE = "Este correo ya está en uso en StaySync. Usa otro correo."


class ManagerOnboarding:
    """Adds a manager without a password to a hotel and sends them the link to define it.

    Shared by the creation of a hotel (HU-38) and the invitation of another manager (HU-41). Runs in
    the caller's transaction with `staysync_platform`: it activates the hotel's context, so the user,
    the token, the email and the hotel's log entry all land in that hotel (RLS). In the hotel's log the
    author is the StaySync member (`platform_user_id`). Nobody from StaySync ever sees or sets the
    password: the manager defines it through the link.
    """

    def __init__(
        self,
        tenant_context: TenantContext,
        users: UserRepository,
        invitation: AccountSetupInvitation,
        hotel_audit_log: AuditLog,
    ) -> None:
        self._tenant_context = tenant_context
        self._users = users
        self._invitation = invitation
        self._hotel_audit_log = hotel_audit_log

    @staticmethod
    def validated(full_name: str, email: str, *, field_prefix: str = "") -> tuple[str, str]:
        """The trimmed name and normalized email, with the same rules as HU-03.

        Errors go on `{field_prefix}full_name` and `{field_prefix}email`.
        """
        name, address = full_name.strip(), normalize_email(email)
        try:
            UserFieldRules.validate_name_and_email(name, address)
        except FieldValidationError as error:
            raise FieldValidationError(f"{field_prefix}{error.field}", error.message) from None
        return name, address

    async def ensure_email_free(self, email: str, *, field: str) -> None:
        if await self._users.find_hotel_access_by_email(email) is not None:
            raise email_unavailable(field)

    async def invite(
        self,
        hotel_id: int,
        full_name: str,
        email: str,
        *,
        actor: AuditActor,
        email_field: str,
        ip_address: str | None = None,
    ) -> User:
        """`full_name` and `email` must come from `validated()`."""
        await self.ensure_email_free(email, field=email_field)
        await self._tenant_context.activate(hotel_id)
        try:
            manager = await self._users.add(
                NewUser(full_name=full_name, email=email, password_hash=None, role=UserRole.MANAGER)
            )
        except EmailAlreadyRegisteredError:  # lost the race against the unique index
            raise email_unavailable(email_field) from None
        await self._invitation.send(manager)
        await self._hotel_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="user_created",
                entity_type="user",
                entity_id=manager.id,
                new_values={
                    "full_name": manager.full_name,
                    "email": manager.email,
                    "role": manager.role,
                    "is_active": manager.is_active,
                },
                ip_address=ip_address,
            )
        )
        return manager


def email_unavailable(field: str) -> ConflictError:
    return ConflictError(
        "email_unavailable", EMAIL_UNAVAILABLE_MESSAGE, {field: [EMAIL_UNAVAILABLE_MESSAGE]}
    )
