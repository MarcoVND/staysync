from backend.application.auth import CreateInitialManager
from backend.domain.errors import HotelNotFoundError
from backend.domain.ports import HotelRepository, TenantContext
from backend.domain.users import User


class CreateManagerForHotel:
    """Invites the first manager of a hotel: finds the hotel, scopes the transaction to it, creates the user."""

    def __init__(
        self,
        hotels: HotelRepository,
        tenant_context: TenantContext,
        create_initial_manager: CreateInitialManager,
    ) -> None:
        self._hotels = hotels
        self._tenant_context = tenant_context
        self._create_initial_manager = create_initial_manager

    async def execute(self, hotel_slug: str, full_name: str, email: str, password: str) -> User:
        hotel_id = await self._hotels.find_id_by_slug(hotel_slug)
        if hotel_id is None:
            raise HotelNotFoundError
        await self._tenant_context.activate(hotel_id)
        return await self._create_initial_manager.execute(full_name, email, password)
