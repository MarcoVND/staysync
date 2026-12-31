from dataclasses import dataclass

from backend.application.platform_hotels.get_hotel_detail import HotelDetailLoader
from backend.application.platform_hotels.hotel_field_rules import normalized_contact
from backend.application.platform_hotels.manager_onboarding import (
    MANAGER_INVITED_ACTION,
    ManagerOnboarding,
)
from backend.application.policies import validate_timezone
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import HotelStatus
from backend.domain.errors import (
    ConflictError,
    FieldValidationError,
    HotelSlugAlreadyExistsError,
    InvalidHotelSlugError,
)
from backend.domain.hotels import INITIAL_HOTEL_STATUSES, HotelDetail, validate_hotel_slug
from backend.domain.ports import HotelRepository, PlatformAuditLog, PlatformHotelRepository

HOTEL_CREATED_ACTION = "hotel_created"

SLUG_INVALID_MESSAGE = (
    "Usa solo minúsculas, números y guiones, sin espacios (por ejemplo hotel-sol)"
)
SLUG_UNAVAILABLE_MESSAGE = "Ese identificador ya lo usa otro hotel"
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
        onboarding: ManagerOnboarding,
        platform_audit_log: PlatformAuditLog,
        loader: HotelDetailLoader,
    ) -> None:
        self._hotels = hotels
        self._provisioner = provisioner
        self._onboarding = onboarding
        self._platform_audit_log = platform_audit_log
        self._loader = loader

    async def execute(self, command: CreateHotelCommand) -> HotelDetail:
        contact = normalized_contact(command.name, command.contact_email, command.contact_phone)
        slug = _valid_slug(command.slug)
        timezone = validate_timezone(command.timezone)
        if command.status not in INITIAL_HOTEL_STATUSES:
            raise FieldValidationError("status", STATUS_MESSAGE)
        manager_name, manager_email = ManagerOnboarding.validated(
            command.manager_full_name, command.manager_email, field_prefix="manager_"
        )

        if await self._hotels.slug_exists(slug):
            raise _slug_unavailable()
        await self._onboarding.ensure_email_free(manager_email, field="manager_email")

        try:
            hotel_id = await self._provisioner.provision(contact.name, slug, timezone)
        except HotelSlugAlreadyExistsError:  # lost the race against the unique index
            raise _slug_unavailable() from None
        hotel = await self._hotels.set_initial_values(hotel_id, command.status, contact)

        actor = AuditActor.platform_member(command.platform_user_id)
        manager = await self._onboarding.invite(
            hotel_id,
            manager_name,
            manager_email,
            actor=actor,
            email_field="manager_email",
            ip_address=command.ip_address,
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


def _valid_slug(slug: str) -> str:
    try:
        return validate_hotel_slug(slug.strip())
    except InvalidHotelSlugError:
        raise FieldValidationError("slug", SLUG_INVALID_MESSAGE) from None


def _slug_unavailable() -> ConflictError:
    return ConflictError(
        "slug_unavailable", SLUG_UNAVAILABLE_MESSAGE, {"slug": [SLUG_UNAVAILABLE_MESSAGE]}
    )
