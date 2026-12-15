from backend.application.sessions import SessionLifecycle
from backend.domain.sessions import Session


class LogoutUser:
    def __init__(self, lifecycle: SessionLifecycle) -> None:
        self._lifecycle = lifecycle

    async def execute(self, session: Session) -> None:
        """Revoke only the given session; the user's other sessions stay active."""
        await self._lifecycle.revoke(session)
