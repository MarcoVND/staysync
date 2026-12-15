from backend.domain.errors import InvalidSessionError
from backend.domain.ports import SessionTokenService, UserSessionRepository


class ResolveSessionHotel:
    """Tells which hotel a session token belongs to, so the request can be scoped to it."""

    def __init__(self, sessions: UserSessionRepository, token_service: SessionTokenService) -> None:
        self._sessions = sessions
        self._token_service = token_service

    async def execute(self, token: str) -> int:
        hotel_id = await self._sessions.find_hotel_id_by_token_hash(self._token_service.hash(token))
        if hotel_id is None:
            raise InvalidSessionError
        return hotel_id
