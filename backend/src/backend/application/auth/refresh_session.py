from backend.application.auth.dto import SessionResult
from backend.application.auth.get_current_user import GetCurrentUser
from backend.application.sessions import SessionLifecycle
from backend.domain.errors import HotelUnavailableError, InvalidSessionError
from backend.domain.ports import HotelProfileReader, TenantContext, UserRepository


class RefreshSession:
    """Exchanges the current refresh token for new tokens; the old refresh token stops working."""

    def __init__(
        self,
        users: UserRepository,
        hotels: HotelProfileReader,
        lifecycle: SessionLifecycle,
        tenant_context: TenantContext,
    ) -> None:
        self._users = users
        self._hotels = hotels
        self._lifecycle = lifecycle
        self._tenant_context = tenant_context

    async def execute(self, refresh_token: str) -> SessionResult:
        claims = self._lifecycle.decode_refresh_token(refresh_token)
        if claims.hotel_id is None:  # pragma: no cover - the token service rejects it first
            raise InvalidSessionError
        # The signed `hid` of the token says which hotel to activate before reading its session.
        await self._tenant_context.activate(claims.hotel_id)
        session = await self._lifecycle.load_for_refresh(claims, refresh_token)

        user = await self._users.get_by_id(session.owner_id)
        if user is None or not user.is_active:
            raise InvalidSessionError
        hotel = await self._hotels.get_current()
        if hotel is None:
            raise InvalidSessionError
        if not hotel.is_available:
            raise HotelUnavailableError

        tokens = await self._lifecycle.rotate(session, user.role.value, hotel.id)
        return SessionResult(tokens=tokens, current_user=GetCurrentUser().execute(user, hotel))
