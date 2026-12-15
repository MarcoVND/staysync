from dataclasses import dataclass

from backend.domain.errors import ExpiredAuthTokenError, InvalidAuthTokenError
from backend.domain.hotels import HotelProfile
from backend.domain.ports import (
    AuthTokenRepository,
    Clock,
    HotelProfileReader,
    TenantContext,
    TokenHasher,
    UserRepository,
)
from backend.domain.tokens import AuthToken
from backend.domain.users import User


@dataclass(frozen=True, slots=True)
class ResolvedAuthToken:
    token: AuthToken
    user: User
    hotel: HotelProfile


class AuthTokenResolver:
    """Opens a link received by email: the token, its user and its hotel, if the link still works.

    The token is found by its hash with a function that crosses hotels (nothing is known yet about
    the request); then the hotel context is set and everything else is a normal query. An unknown
    token is `InvalidAuthTokenError`; used, expired, deactivated user and unavailable hotel are all
    `ExpiredAuthTokenError`, so the answer does not reveal which one it is.
    """

    def __init__(
        self,
        tokens: AuthTokenRepository,
        users: UserRepository,
        hotels: HotelProfileReader,
        tenant_context: TenantContext,
        token_hasher: TokenHasher,
        clock: Clock,
    ) -> None:
        self._tokens = tokens
        self._users = users
        self._hotels = hotels
        self._tenant_context = tenant_context
        self._token_hasher = token_hasher
        self._clock = clock

    async def resolve(self, raw_token: str) -> ResolvedAuthToken:
        token_hash = self._token_hasher.hash(raw_token)
        hotel_id = await self._tokens.find_hotel_id_by_hash(token_hash)
        if hotel_id is None:
            raise InvalidAuthTokenError
        await self._tenant_context.activate(hotel_id)

        token = await self._tokens.get_by_hash(token_hash)
        user = await self._users.get_by_id(token.user_id) if token is not None else None
        hotel = await self._hotels.get_current()
        if token is None or user is None or hotel is None:  # pragma: no cover - same hotel's rows
            raise InvalidAuthTokenError
        if (
            not token.is_usable_at(self._clock.now())
            or not user.is_active
            or not hotel.is_available
        ):
            raise ExpiredAuthTokenError
        return ResolvedAuthToken(token=token, user=user, hotel=hotel)
