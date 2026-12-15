from backend.application.auth.dto import AuthenticatedSession
from backend.application.sessions import SessionLifecycle
from backend.domain.errors import HotelUnavailableError, InvalidSessionError
from backend.domain.ports import HotelProfileReader, UserRepository
from backend.domain.tokens import TokenClaims


class AuthenticateSession:
    """Runs on every request: the session, the user and the hotel must all still be usable.

    The hotel context must already be active (`get_hotel_scope`). Checking the hotel here, and not
    only when refreshing, makes suspending or cancelling a hotel take effect immediately.
    """

    def __init__(
        self,
        users: UserRepository,
        hotels: HotelProfileReader,
        lifecycle: SessionLifecycle,
    ) -> None:
        self._users = users
        self._hotels = hotels
        self._lifecycle = lifecycle

    async def execute(self, claims: TokenClaims) -> AuthenticatedSession:
        session = await self._lifecycle.load_for_access(claims)
        user = await self._users.get_by_id(session.owner_id)
        if user is None or not user.is_active:
            raise InvalidSessionError
        hotel = await self._hotels.get_current()
        if hotel is None:
            raise InvalidSessionError
        if not hotel.is_available:
            raise HotelUnavailableError

        await self._lifecycle.record_activity(session)
        return AuthenticatedSession(user=user, hotel=hotel, session=session)
