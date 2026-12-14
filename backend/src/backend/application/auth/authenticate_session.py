from datetime import timedelta

from backend.application.auth.dto import AuthenticatedSession
from backend.domain.errors import InvalidSessionError
from backend.domain.ports import Clock, SessionTokenService, UserRepository, UserSessionRepository


class AuthenticateSession:
    def __init__(
        self,
        users: UserRepository,
        sessions: UserSessionRepository,
        token_service: SessionTokenService,
        clock: Clock,
        session_idle_timeout: timedelta,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._token_service = token_service
        self._clock = clock
        self._session_idle_timeout = session_idle_timeout

    async def execute(self, token: str) -> AuthenticatedSession:
        session = await self._sessions.get_by_token_hash(self._token_service.hash(token))
        if session is None:
            raise InvalidSessionError

        now = self._clock.now()
        if not session.is_active_at(now, self._session_idle_timeout):
            raise InvalidSessionError

        user = await self._users.get_by_id(session.user_id)
        if user is None or not user.is_active:
            raise InvalidSessionError

        await self._sessions.update_last_activity(session.id, now)
        return AuthenticatedSession(user=user, session=session)
