from backend.application.auth import CreateInitialManager
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import HotelNotFoundError
from backend.domain.ports import AuditLog, HotelRepository, TenantContext
from backend.domain.users import User


class CreateManagerForHotel:
    """Invites the first manager of a hotel: finds the hotel, scopes the transaction to it, creates the user."""

    def __init__(
        self,
        hotels: HotelRepository,
        tenant_context: TenantContext,
        create_initial_manager: CreateInitialManager,
        audit_log: AuditLog,
    ) -> None:
        self._hotels = hotels
        self._tenant_context = tenant_context
        self._create_initial_manager = create_initial_manager
        self._audit_log = audit_log

    async def execute(
        self,
        hotel_slug: str,
        full_name: str,
        email: str,
        password: str,
        actor: AuditActor | None = None,
        ip_address: str | None = None,
    ) -> User:
        hotel_id = await self._hotels.find_id_by_slug(hotel_slug)
        if hotel_id is None:
            raise HotelNotFoundError
        await self._tenant_context.activate(hotel_id)
        manager = await self._create_initial_manager.execute(full_name, email, password)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=actor or AuditActor.system(),
                action="create",
                entity_type="user",
                entity_id=manager.id,
                new_values={
                    "full_name": manager.full_name,
                    "email": manager.email,
                    "role": manager.role,
                    "location_id": manager.location_id,
                    "is_active": manager.is_active,
                },
                ip_address=ip_address,
            )
        )
        return manager
