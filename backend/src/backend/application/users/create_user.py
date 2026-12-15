from dataclasses import dataclass, replace

from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import (
    EmailAlreadyRegisteredError,
    EmailUnavailableError,
    FieldValidationError,
)
from backend.domain.locations import Location
from backend.domain.ports import AuditLog, LocationRepository, UserRepository
from backend.domain.users import (
    MAX_FULL_NAME_LENGTH,
    NewUser,
    User,
    UserRole,
    is_valid_email,
    normalize_email,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre del usuario"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_FULL_NAME_LENGTH} caracteres"
EMAIL_INVALID_MESSAGE = "Escribe un correo válido"
LOCATION_REQUIRED_MESSAGE = "Selecciona la locación del personal de limpieza"
LOCATION_NOT_ALLOWED_MESSAGE = "Solo el personal de limpieza tiene una locación asignada"
LOCATION_UNAVAILABLE_MESSAGE = "Selecciona una locación activa del hotel"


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

    `location_id` is required for housekeeping (an active location of the hotel) and rejected for
    the other roles (422), so a stored location always means "where this person cleans".
    """

    def __init__(
        self,
        users: UserRepository,
        locations: LocationRepository,
        invitation: AccountSetupInvitation,
        audit_log: AuditLog,
    ) -> None:
        self._users = users
        self._locations = locations
        self._invitation = invitation
        self._audit_log = audit_log

    async def execute(self, command: CreateUserCommand) -> User:
        full_name = command.full_name.strip()
        email = normalize_email(command.email)
        self._validate_fields(full_name, email)
        location = await self._resolve_location(command.role, command.location_id)
        await self._ensure_email_is_free(email)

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

    @staticmethod
    def _validate_fields(full_name: str, email: str) -> None:
        if not full_name:
            raise FieldValidationError("full_name", NAME_REQUIRED_MESSAGE)
        if len(full_name) > MAX_FULL_NAME_LENGTH:
            raise FieldValidationError("full_name", NAME_TOO_LONG_MESSAGE)
        if not is_valid_email(email):
            raise FieldValidationError("email", EMAIL_INVALID_MESSAGE)

    async def _resolve_location(self, role: UserRole, location_id: int | None) -> Location | None:
        if role is not UserRole.HOUSEKEEPING:
            if location_id is not None:
                raise FieldValidationError("location_id", LOCATION_NOT_ALLOWED_MESSAGE)
            return None
        if location_id is None:
            raise FieldValidationError("location_id", LOCATION_REQUIRED_MESSAGE)
        location = await self._locations.get_active(location_id)
        if (
            location is None
        ):  # unknown, inactive, or of another hotel (hidden by row-level security)
            raise FieldValidationError("location_id", LOCATION_UNAVAILABLE_MESSAGE)
        return location

    async def _ensure_email_is_free(self, normalized_email: str) -> None:
        # The lookup crosses hotels on purpose: an email identifies one account in all of StaySync.
        if await self._users.find_hotel_access_by_email(normalized_email) is not None:
            raise EmailUnavailableError
