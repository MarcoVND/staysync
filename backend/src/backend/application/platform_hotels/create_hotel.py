from dataclasses import dataclass

from backend.application.platform_hotels.get_hotel_detail import HotelDetailLoader
from backend.application.platform_hotels.hotel_field_rules import normalized_contact
from backend.application.policies import validate_timezone
from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.application.users.user_field_rules import UserFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    ConflictError,
    EmailAlreadyRegisteredError,
    FieldValidationError,
    HotelSlugAlreadyExistsError,
    InvalidHotelSlugError,
)
from backend.domain.hotels import INITIAL_HOTEL_STATUSES, HotelDetail, validate_hotel_slug
from backend.domain.ports import (
    AuditLog,
    HotelRepository,
    PlatformAuditLog,
    PlatformHotelRepository,
    TenantContext,
    UserRepository,
)
from backend.domain.users import NewUser, User, UserRole, normalize_email

HOTEL_CREATED_ACTION = "hotel_created"
MANAGER_INVITED_ACTION = "manager_invited"

SLUG_INVALID_MESSAGE = (
    "Usa solo minúsculas, números y guiones, sin espacios (por ejemplo hotel-sol)"
)
SLUG_UNAVAILABLE_MESSAGE = "Ese identificador ya lo usa otro hotel"
EMAIL_UNAVAILABLE_MESSAGE = "Este correo ya está en uso en StaySync. Usa otro correo."
STATUS_MESSAGE = "Elige si el hotel empieza en prueba o activo"


@dataclass(frozen=True, slots=True)
class CreateHotelCommand:
    name: str
    slug: str
    timezone: str
    status: HotelStatus
    contact_email: str | None
    contact_phone: str | None
    manager_full_name: str
    manager_email: str
    platform_user_id: int
    ip_address: str | None = None


class CreateHotelWithManager:
    """A super admin creates a client hotel and invites its first manager, all or nothing (HU-38).

    One transaction: `provision_hotel()` (settings with the default policies and the four extra
    charges), the starting status and contact, the hotel context, the manager without a password,
    their setup link and its queued email. A taken slug or email answers 409 saying which one, and
    nothing is written. Records `hotel_created` and `manager_invited` in the platform log, and the
    creation of the manager in the hotel's own log with the StaySync member as its author.
    """

    def __init__(
        self,
        hotels: PlatformHotelRepository,
        provisioner: HotelRepository,
        tenant_context: TenantContext,
        users: UserRepository,
        invitation: AccountSetupInvitation,
        platform_audit_log: PlatformAuditLog,
        hotel_audit_log: AuditLog,
        loader: HotelDetailLoader,
    ) -> None:
        self._hotels = hotels
        self._provisioner = provisioner
        self._tenant_context = tenant_context
        self._users = users
        self._invitation = invitation
        self._platform_audit_log = platform_audit_log
        self._hotel_audit_log = hotel_audit_log
        self._loader = loader

    async def execute(self, command: CreateHotelCommand) -> HotelDetail:
        contact = normalized_contact(command.name, command.contact_email, command.contact_phone)
        slug = _valid_slug(command.slug)
        timezone = validate_timezone(command.timezone)
        if command.status not in INITIAL_HOTEL_STATUSES:
            raise FieldValidationError("status", STATUS_MESSAGE)
        manager_name = command.manager_full_name.strip()
        manager_email = normalize_email(command.manager_email)
        _validate_manager(manager_name, manager_email)

        if await self._hotels.slug_exists(slug):
            raise _slug_unavailable()
        if await self._users.find_hotel_access_by_email(manager_email) is not None:
            raise _email_unavailable()

        try:
            hotel_id = await self._provisioner.provision(contact.name, slug, timezone)
        except HotelSlugAlreadyExistsError:  # lost the race against the unique index
            raise _slug_unavailable() from None
        hotel = await self._hotels.set_initial_values(hotel_id, command.status, contact)

        await self._tenant_context.activate(hotel_id)
        manager = await self._add_manager(manager_name, manager_email)
        await self._invitation.send(manager)

        actor = AuditActor.platform_member(command.platform_user_id)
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
                ip_address=command.ip_address,
            )
        )
        await self._platform_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action=HOTEL_CREATED_ACTION,
                entity_type="hotel",
                entity_id=hotel_id,
                new_values={
                    **contact.as_audited_fields(),
                    "slug": slug,
                    "timezone": timezone,
                    "status": command.status,
                },
                ip_address=command.ip_address,
            ),
            hotel_id=hotel_id,
        )
        await self._platform_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action=MANAGER_INVITED_ACTION,
                entity_type="user",
                entity_id=manager.id,
                new_values={"full_name": manager.full_name, "email": manager.email},
                ip_address=command.ip_address,
            ),
            hotel_id=hotel_id,
        )
        return await self._loader.load(hotel)

    async def _add_manager(self, full_name: str, email: str) -> User:
        try:
            return await self._users.add(
                NewUser(full_name=full_name, email=email, password_hash=None, role=UserRole.MANAGER)
            )
        except EmailAlreadyRegisteredError:  # lost the race against the unique index
            raise _email_unavailable() from None


def _valid_slug(slug: str) -> str:
    try:
        return validate_hotel_slug(slug.strip())
    except InvalidHotelSlugError:
        raise FieldValidationError("slug", SLUG_INVALID_MESSAGE) from None


def _validate_manager(full_name: str, email: str) -> None:
    """The same rules as a user created by a manager (HU-03), reported on the manager's fields."""
    try:
        UserFieldRules.validate_name_and_email(full_name, email)
    except FieldValidationError as error:
        raise FieldValidationError(f"manager_{error.field}", error.message) from None


def _slug_unavailable() -> ConflictError:
    return ConflictError(
        "slug_unavailable", SLUG_UNAVAILABLE_MESSAGE, {"slug": [SLUG_UNAVAILABLE_MESSAGE]}
    )


def _email_unavailable() -> ConflictError:
    return ConflictError(
        "email_unavailable",
        EMAIL_UNAVAILABLE_MESSAGE,
        {"manager_email": [EMAIL_UNAVAILABLE_MESSAGE]},
    )
