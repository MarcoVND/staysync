from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.hotels import validate_hotel_slug
from backend.domain.ports import HotelRepository, PlatformAuditLog

HOTEL_ENTITY_TYPE = "hotel"
HOTEL_CREATED_ACTION = "hotel_created"


class CreateHotel:
    def __init__(self, hotels: HotelRepository, audit_log: PlatformAuditLog) -> None:
        self._hotels = hotels
        self._audit_log = audit_log

    async def execute(
        self,
        name: str,
        slug: str,
        timezone: str,
        actor: AuditActor | None = None,
        ip_address: str | None = None,
    ) -> int:
        """Create the hotel and record it in the platform log (default actor: the system, i.e. automatic)."""
        clean_name = name.strip()
        valid_slug = validate_hotel_slug(slug)
        hotel_id = await self._hotels.provision(clean_name, valid_slug, timezone)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor or AuditActor.system(),
                action=HOTEL_CREATED_ACTION,
                entity_type=HOTEL_ENTITY_TYPE,
                entity_id=hotel_id,
                new_values={"name": clean_name, "slug": valid_slug, "timezone": timezone},
                ip_address=ip_address,
            ),
            hotel_id=hotel_id,
        )
        return hotel_id
