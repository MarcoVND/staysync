from backend.domain.ports import Clock, UserSessionRepository
from backend.domain.sessions import UserSession


class LogoutUser:
    def __init__(self, sessions: UserSessionRepository, clock: Clock) -> None:
        self._sessions = sessions
        self._clock = clock

    async def execute(self, session: UserSession) -> None:
        """Revoke only the given session; the user's other sessions stay active."""
        await self._sessions.revoke(session.id, self._clock.now())
